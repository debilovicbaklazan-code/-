# meta developer: @palko
# scope: hikka_only
# scope: hikka_min 1.3.0

import asyncio
import random
import time
from .. import loader, utils


@loader.tds
class SmartFarmMod(loader.Module):
    """Умный авто-фарм с анти-флудом и контролем статуса"""

    strings = {
        "name": "SmartFarm",
        "cfg_chat_id": "ID чата или бота, куда слать команду (0 — текущий чат)",
        "cfg_cmd": "Команда для отправки (например: фарм)",
        "cfg_min_sec": "Минимальный интервал в секундах (по умолчанию 4 часа = 14400)",
        "cfg_jitter_sec": "Случайный разброс в секундах (чтобы не было ровно по таймеру)",
        "started": "<b>[SmartFarm]</b> Запущен. Команда: <code>{}</code>, цель: <code>{}</code>.",
        "stopped": "<b>[SmartFarm]</b> Остановлен.",
        "sent": "<b>[SmartFarm]</b> Отправлено: <code>{}</code>. Следующий раз через ~<b>{} мин</b>.",
        "status_on": (
            "<b>[SmartFarm]</b> Статус: <b>активен</b>\n"
            "• Цель: <code>{}</code>\n"
            "• Команда: <code>{}</code>\n"
            "• Отправок за сессию: <b>{}</b>\n"
            "• До следующей отправки: <b>{} сек</b>"
        ),
        "status_off": "<b>[SmartFarm]</b> Статус: <b>выключен</b>\n• Отправок за сессию: <b>{}</b>",
        "no_target": "<b>[SmartFarm]</b> Не задан ID чата и нет текущего чата.",
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "chat_id",
                0,
                lambda: self.strings["cfg_chat_id"],
                validator=loader.validators.Integer(),
            ),
            loader.ConfigValue(
                "command",
                "фарм",
                lambda: self.strings["cfg_cmd"],
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "min_interval",
                14400,
                lambda: self.strings["cfg_min_sec"],
                validator=loader.validators.Integer(minimum=5),
            ),
            loader.ConfigValue(
                "jitter",
                180,
                lambda: self.strings["cfg_jitter_sec"],
                validator=loader.validators.Integer(minimum=0),
            ),
        )
        self._task = None
        self._running = False
        self._count = 0
        self._next_ts = 0.0

    async def client_ready(self, client, db):
        self.client = client
        self.db = db

    async def on_unload(self):
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()

    def _resolve_target(self, message):
        if self.config["chat_id"] != 0:
            return self.config["chat_id"]
        return message.chat_id

    async def _loop(self, target):
        while self._running:
            try:
                await self.client.send_message(target, self.config["command"])
                self._count += 1
            except Exception as e:
                await self.client.send_message(
                    "me",
                    f"<b>[SmartFarm]</b> Ошибка отправки: <code>{utils.escape_html(str(e))}</code>",
                )

            delay = self.config["min_interval"] + random.randint(0, self.config["jitter"])
            self._next_ts = time.monotonic() + delay
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                break

    @loader.command()
    async def farmstart(self, message):
        """Запустить авто-отправку команды"""
        target = self._resolve_target(message)
        if not target:
            await utils.answer(message, self.strings["no_target"])
            return

        if self._running:
            self._running = False
            if self._task and not self._task.done():
                self._task.cancel()

        self._running = True
        self._task = asyncio.create_task(self._loop(target))
        await utils.answer(
            message,
            self.strings["started"].format(utils.escape_html(self.config["command"]), target),
        )

    @loader.command()
    async def farmstop(self, message):
        """Остановить авто-отправку"""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            self._task = None
        await utils.answer(message, self.strings["stopped"])

    @loader.command()
    async def farmnow(self, message):
        """Отправить команду прямо сейчас"""
        target = self._resolve_target(message)
        if not target:
            await utils.answer(message, self.strings["no_target"])
            return

        await self.client.send_message(target, self.config["command"])
        self._count += 1
        delay = self.config["min_interval"] + random.randint(0, self.config["jitter"])
        await utils.answer(
            message,
            self.strings["sent"].format(utils.escape_html(self.config["command"]), delay // 60),
        )

    @loader.command()
    async def farmstat(self, message):
        """Показать статус модуля"""
        if self._running:
            rem = max(0, int(self._next_ts - time.monotonic()))
            text = self.strings["status_on"].format(
                self._resolve_target(message),
                utils.escape_html(self.config["command"]),
                self._count,
                rem,
            )
        else:
            text = self.strings["status_off"].format(self._count)
        await utils.answer(message, text)
