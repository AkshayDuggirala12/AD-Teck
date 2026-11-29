from sqlalchemy.orm import Session

import models


def log_manager_action(db: Session, manager_id: int, action_type: str, target_user_id: int, target_role: str):
    log_entry = models.ManagerActionLog(
        manager_id=manager_id,
        action_type=action_type,
        target_user_id=target_user_id,
        target_role=target_role
    )
    db.add(log_entry)
