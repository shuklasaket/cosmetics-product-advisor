"""One session-owned worker; only explicit submissions authorize graph dispatch."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from threading import RLock, Thread

from schemas.controller import ControllerEvent, ControllerResult, IntakeView
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeDraft, IntakeSession
from schemas.preferences import PRODUCT_FINISHES, ProductFinish
from schemas.requirements import Preferences
from schemas.settings import Settings
from services.intake import valid_turn
from services.recommendation_controller import RecommendationController
from services.run_control import RunSignal

ControllerFactory = Callable[
    [Settings, Callable[[ControllerEvent], None]], RecommendationController
]


def _controller(
    settings: Settings, callback: Callable[[ControllerEvent], None]
) -> RecommendationController:
    return RecommendationController(settings, on_event=callback)


@dataclass(frozen=True)
class WorkerSnapshot:
    status: str
    request_version: int
    events: tuple[ControllerEvent, ...] = ()
    result: ControllerResult | None = field(default=None, repr=False)
    error: str | None = None


@dataclass(frozen=True, repr=False)
class _Job:
    view: IntakeView
    rules: IngredientRuleSet
    signal: RunSignal


class ConversationWorker:
    """No global registry, Streamlit calls, persistent history or detached result queue.

    At most one daemon executes per session. A submit may replace one pending job;
    the old transport unwinds under existing timeouts before that authorized job starts.
    Polling never creates work. Controller publication is the only result authority.
    """

    def __init__(
        self, settings: Settings, *, controller_factory: ControllerFactory = _controller
    ) -> None:
        self.settings = Settings.model_validate(settings.model_dump())
        self._factory = controller_factory
        self._lock = RLock()
        self._thread: Thread | None = None
        self._active: RunSignal | None = None
        self._pending: _Job | None = None
        self._signal: RunSignal | None = None
        self._session = IntakeSession()
        self._turns: tuple[str, ...] = ()
        self._events: tuple[ControllerEvent, ...] = ()
        self._status = "idle"
        self._error: str | None = None

    @property
    def session(self) -> IntakeSession:
        with self._lock:
            self._adopt()
            return self._session

    @property
    def turns(self) -> tuple[str, ...]:
        with self._lock:
            return self._turns

    def _adopt(self) -> None:
        result = self._signal.result if self._signal else None
        if (
            result is not None
            and result.request_version == self._session.request_version
            and result.intake is not None
            and result.intake.status in {"ready", "awaiting_input"}
        ):
            self._session = result.intake.session

    def submit(
        self, text: str, rules: IngredientRuleSet, *, default_finish: ProductFinish | None = None
    ) -> None:
        if not valid_turn(text):
            raise ValueError("Enter a non-empty request of at most 2,048 UTF-8 bytes.")
        if default_finish is not None and default_finish not in PRODUCT_FINISHES:
            raise ValueError("Unsupported preference default.")
        checked_rules = IngredientRuleSet.model_validate_json(rules.model_dump_json())
        with self._lock:
            self._adopt()
            if self._signal:
                self._signal.cancel()
            if self._active:
                self._active.cancel()
            # Only initialize an untouched conversation. Python-validated current-turn
            # quotes override this ordinary draft value; no memory tool enters a role.
            if not self._turns and default_finish is not None:
                self._session = IntakeSession(
                    request_version=self._session.request_version,
                    draft=IntakeDraft(preferences=Preferences(finish=default_finish)),
                )
            view = IntakeView(text=text, session=self._session)
            signal = RunSignal(view.request_version)
            self._session = IntakeSession(
                request_version=view.request_version, draft=self._session.draft
            )
            self._turns = (*self._turns, text)[-12:]
            self._events, self._error = (), None
            self._signal = signal
            self._pending = _Job(view, checked_rules, signal)
            self._status = "queued" if self._thread is not None else "running"
            if self._thread is None:
                self._thread = Thread(target=self._work, daemon=True, name="advisor-conversation")
                self._thread.start()

    def _event(self, signal: RunSignal, event: ControllerEvent) -> None:
        checked = ControllerEvent.model_validate_json(event.model_dump_json())
        with self._lock:
            if signal is self._signal and self._status == "running":
                self._events = (*self._events, checked)[-64:]

    def _work(self) -> None:
        while True:
            with self._lock:
                job = self._pending
                self._pending = None
                if job is None:
                    self._active, self._thread = None, None
                    return
                self._active = job.signal
                self._status = "running"
            try:
                controller = self._factory(self.settings, partial(self._event, job.signal))
                # Never publish the return value independently of RunSignal.
                controller.run(job.view, job.signal, rules=job.rules)
                with self._lock:
                    if job.signal is self._signal and self._status == "running":
                        result = job.signal.result
                        self._status = result.status if result else "failed"
                        self._error = None if result else "unavailable"
                        self._adopt()
            except Exception:
                # Worker exceptions must never expose private payloads to UI/logs.
                with self._lock:
                    if job.signal is self._signal:
                        job.signal.cancel()
                        self._status, self._error = "failed", "unavailable"
            finally:
                del job

    def snapshot(self) -> WorkerSnapshot:
        with self._lock:
            self._adopt()
            return WorkerSnapshot(
                self._status,
                self._session.request_version,
                self._events,
                self._signal.result if self._signal else None,
                self._error,
            )

    def cancel(self) -> None:
        with self._lock:
            self._adopt()
            if self._signal:
                self._signal.cancel()
            if self._active:
                self._active.cancel()
            self._pending = None
            self._status, self._error = "cancelled", None

    def reset(self) -> None:
        with self._lock:
            self.cancel()
            self._signal = None
            self._session = IntakeSession(request_version=self._session.request_version + 1)
            self._turns, self._events = (), ()
            self._status = "idle"

    def configure(self, settings: Settings) -> None:
        """Invalidate private state without creating a second session worker."""
        checked = Settings.model_validate(settings.model_dump())
        with self._lock:
            self.reset()
            self.settings = checked

    def wait(self, timeout: float) -> bool:
        """Bounded test/replay join; the UI never waits on a worker."""
        with self._lock:
            thread = self._thread
        if thread:
            thread.join(timeout)
        with self._lock:
            return self._thread is None
