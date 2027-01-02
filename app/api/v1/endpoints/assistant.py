from fastapi import APIRouter, Depends

from app.api.deps import AgentServiceDep, AssistantServiceDep, enforce_ai_rate_limit
from app.core.security import get_current_principal
from app.schemas.assistant import AgentResponse, AskRequest, AskResponse
from app.schemas.common import ErrorResponse

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Ask a question about the book catalogue",
    # The rate limiter runs first, so over-limit callers never reach (or cost) OpenAI.
    dependencies=[Depends(get_current_principal), Depends(enforce_ai_rate_limit)],
    responses={
        400: {"model": ErrorResponse, "description": "Question blocked by input guardrails"},
        429: {
            "model": ErrorResponse,
            "description": "Rate limit exceeded (ours: has a Retry-After header) or provider rate limit",
        },
        502: {
            "model": ErrorResponse,
            "description": "AI provider failed or returned invalid output",
        },
        503: {
            "model": ErrorResponse,
            "description": "AI assistant not configured (missing API key)",
        },
        504: {"model": ErrorResponse, "description": "AI provider timed out"},
    },
)
def ask_assistant(payload: AskRequest, service: AssistantServiceDep) -> AskResponse:
    """Answer a natural-language question using the catalogue data and OpenAI.

    **Safeguards**
    - *Rate limiting*: per-client and global request limits (see `X-RateLimit-*` headers).
    - *Input rails*: obvious prompt-injection attempts are rejected with 400.
    - *Output rails*: the reply must be valid JSON, may not leak prompt text or keys,
      and every cited book id must exist in the catalogue. Otherwise the answer is
      replaced by a standard refusal (`refused: true`).

    Requires `APP_OPENAI_API_KEY` to be set on the server.
    """
    return service.ask(payload.question)


@router.post(
    "/agent",
    response_model=AgentResponse,
    summary="Ask the book agent (it looks things up with tools)",
    dependencies=[Depends(get_current_principal), Depends(enforce_ai_rate_limit)],
    responses={
        400: {"model": ErrorResponse, "description": "Question blocked by input guardrails"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
        502: {
            "model": ErrorResponse,
            "description": "AI provider failed or returned invalid output",
        },
        503: {
            "model": ErrorResponse,
            "description": "AI assistant not configured (missing API key)",
        },
        504: {"model": ErrorResponse, "description": "AI provider timed out"},
    },
)
def ask_agent(payload: AskRequest, service: AgentServiceDep) -> AgentResponse:
    """Like `/ask`, but the model searches the catalogue with read-only tools.

    **Safeguards**
    - Same auth, rate limits and input rails as `/ask`.
    - *Step limit*: the model may be called at most `APP_AGENT_MAX_STEPS` times per question.
      If it is still not done, the answer is a standard refusal (`step_limit`).
    - *Our code runs the tools*: allow-listed, read-only, arguments validated.
    - *Grounding*: every cited book id must have been returned by a tool during this question.
    """
    return service.ask(payload.question)
