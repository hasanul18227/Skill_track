import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer

logger = logging.getLogger(__name__)


class UserNotificationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            logger.warning("Notification socket refused: no signed-in user. Check the session cookie and host name.")
            await self.close(code=4401)
            return

        self.notification_group = f"user_{user.pk}"
        await self.channel_layer.group_add(self.notification_group, self.channel_name)
        await self.accept()
        logger.info("Notification socket connected for %s", user.username)

    async def disconnect(self, close_code):
        group = getattr(self, "notification_group", None)
        if group:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def notification(self, event):
        await self.send_json(event["payload"])
