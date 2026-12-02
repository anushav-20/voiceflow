from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import ApiError, get_current_user
from ..models import Agent, User
from ..schemas import AgentIn, AgentOut, AgentPatch
from ..services.plans import get_plan

router = APIRouter(prefix="/api/agents", tags=["agents"])


async def owned_agent(db: AsyncSession, user: User, agent_id: str) -> Agent:
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.user_id != user.id:  # 404, not 403: don't reveal other tenants' ids
        raise ApiError(404, "not_found", "Agent not found")
    return agent


@router.get("", response_model=list[AgentOut])
async def list_agents(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(Agent).where(Agent.user_id == user.id).order_by(Agent.created_at.desc()))).scalars().all()


@router.post("", response_model=AgentOut, status_code=201)
async def create_agent(body: AgentIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    plan = get_plan(user.plan)
    count = (await db.execute(select(func.count()).select_from(Agent).where(Agent.user_id == user.id))).scalar_one()
    if count >= plan.max_agents:
        raise ApiError(402, "agent_limit", f"The {plan.name} plan allows {plan.max_agents} agents. Upgrade to add more.")
    agent = Agent(user_id=user.id, **body.model_dump())
    db.add(agent)
    await db.commit()
    return agent


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await owned_agent(db, user, agent_id)


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: str, body: AgentPatch, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    agent = await owned_agent(db, user, agent_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(agent, field, value)
    await db.commit()
    return agent


@router.post("/{agent_id}/deploy", response_model=AgentOut)
async def deploy_agent(agent_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    agent = await owned_agent(db, user, agent_id)
    agent.status = "deployed"
    await db.commit()
    return agent


@router.post("/{agent_id}/pause", response_model=AgentOut)
async def pause_agent(agent_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    agent = await owned_agent(db, user, agent_id)
    agent.status = "paused"
    await db.commit()
    return agent


@router.delete("/{agent_id}", status_code=204)
async def delete_agent(agent_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    agent = await owned_agent(db, user, agent_id)
    await db.delete(agent)
    await db.commit()
