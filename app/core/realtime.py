from typing import Dict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: Dict[int, WebSocket] = {}

    async def connect(self, websocket: WebSocket, partner_id: int) -> None:
        await websocket.accept()
        self.active_connections[partner_id] = websocket
        print(f"Partner {partner_id} connected for live alerts!")

    def disconnect(self, partner_id: int) -> None:
        if partner_id in self.active_connections:
            del self.active_connections[partner_id]
            print(f"Partner {partner_id} disconnected!")

    async def send_personal_message(self, message: dict, user_id: int) -> None:
        if user_id in self.active_connections:
            websocket = self.active_connections[user_id]
            await websocket.send_json(message)


manager = ConnectionManager()


async def broadcast_shift_taken(shift_id: int) -> None:
    message = {"type": "SHIFT_TAKEN", "shift_id": shift_id}
    for partner_id, websocket in list(manager.active_connections.items()):
        try:
            await websocket.send_json(message)
        except Exception:
            pass
