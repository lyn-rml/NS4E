"""Companies (US-01) and the building tree used by the Building screen (US-02, US-03)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.deps import current_user
from app.db import get_db
from app.models import AppUser, Company, Equipment, LocationNode, Sensor
from app.ownership import get_owned
from app.routers.common import apply_update, create_row, delete_row
from app.schemas import (
    CompanyCreate,
    CompanyRead,
    CompanyTree,
    CompanyUpdate,
    EquipmentDetail,
    NodeRead,
    SensorWithThresholds,
    TreeNode,
)

router = APIRouter(tags=["companies"])

# selectinload: load each level of the tree with ONE extra query per level,
# instead of one query per zone, per station, per machine (the "N+1 problem").
_SENSORS = selectinload(LocationNode.sensors).selectinload(Sensor.thresholds)
_EQUIPMENT_SENSORS = selectinload(LocationNode.equipment).selectinload(Equipment.sensors).selectinload(Sensor.thresholds)
_EQUIPMENT_ACTUATORS = selectinload(LocationNode.equipment).selectinload(Equipment.actuators)
NODE_DETAIL_OPTIONS = (_SENSORS, _EQUIPMENT_SENSORS, _EQUIPMENT_ACTUATORS)


@router.get("/companies", response_model=list[CompanyRead])
def list_companies(db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> list[Company]:
    """The companies administered by the logged-in user."""
    return list(db.scalars(select(Company).where(Company.admin_id == user.id).order_by(Company.id)))


@router.post("/companies", status_code=status.HTTP_201_CREATED, response_model=CompanyRead)
def create_company(
    body: CompanyCreate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Company:
    """Add a company; the logged-in user becomes its administrator."""
    company = Company(**body.model_dump(), admin_id=user.id)
    create_row(db, company)
    return company


@router.get("/companies/{company_id}", response_model=CompanyRead)
def read_company(company_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> Company:
    return get_owned(db, Company, company_id, user)


@router.patch("/companies/{company_id}", response_model=CompanyRead)
def update_company(
    company_id: int, body: CompanyUpdate, db: Session = Depends(get_db), user: AppUser = Depends(current_user)
) -> Company:
    company = get_owned(db, Company, company_id, user)
    apply_update(db, company, body)
    return company


@router.delete("/companies/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> None:
    """Delete the company and, by cascade, all its zones, stations, machines and data."""
    delete_row(db, get_owned(db, Company, company_id, user))


def _tree_node(node: LocationNode) -> TreeNode:
    """Convert a node (and its stations, recursively) into the tree schema."""
    return TreeNode(
        **NodeRead.model_validate(node).model_dump(),
        sensors=[SensorWithThresholds.model_validate(sensor) for sensor in node.sensors],
        equipment=[EquipmentDetail.model_validate(machine) for machine in node.equipment],
        stations=[_tree_node(station) for station in node.children],
    )


@router.get("/companies/{company_id}/tree", response_model=CompanyTree)
def company_tree(company_id: int, db: Session = Depends(get_db), user: AppUser = Depends(current_user)) -> CompanyTree:
    """Zones -> stations -> equipment, sensors (with thresholds) and actuators, in one answer."""
    company = get_owned(db, Company, company_id, user)
    zones = db.scalars(
        select(LocationNode)
        .where(LocationNode.company_id == company.id, LocationNode.node_type == "zone")
        .order_by(LocationNode.id)
        .options(
            *NODE_DETAIL_OPTIONS,
            # The same details for the stations inside each zone.
            *(selectinload(LocationNode.children).options(option) for option in NODE_DETAIL_OPTIONS),
        )
    )
    return CompanyTree(
        **CompanyRead.model_validate(company).model_dump(),
        zones=[_tree_node(zone) for zone in zones],
    )
