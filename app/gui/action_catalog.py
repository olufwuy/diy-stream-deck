"""Каталог действий для окна выбора (категории и тексты — из ActionPicker.dc.html).

Каждое действие либо доступно сейчас (и знает, как превратиться в кнопку config.json),
либо помечено, на каком этапе появится: в окне оно видно, но выбрать его нельзя.
Важно: доступным делаем только то, что понимает config.py — иначе сохранение не пройдёт проверку.
"""

from dataclasses import dataclass
from typing import Optional

import audio
import macros
import presets
from gui.describe import ButtonView
from i18n import tr

# Поля, которые зависят от типа действия; остальные (подпись, иконка, цвет…) при смене действия сохраняются.
ACTION_FIELDS = ("action", "keys", "app", "command", "preset", "text", "macro", "step", "target", "path", "args",
                 "url", "method", "body")

DEFAULT_KEY = "f13"
DEFAULT_COMBO = "ctrl+shift+m"
DEFAULT_MEDIA_KEY = "play_pause"
DEFAULT_MEDIA_APP = "spotify"


def obs_default_targets() -> dict[str, str]:
    """Имя по умолчанию; настоящее выбирают из списка OBS."""
    return {"scene": tr("Scene"), "source_mute": "Mic/Aux", "source_visible": tr("Source")}


def media_keys() -> list[tuple[str, str]]:
    """Системные медиаклавиши (имена из keys.py) — для списка в панели кнопки."""
    return [
        ("play_pause", tr("Play / pause")),
        ("next_track", tr("Next track")),
        ("prev_track", tr("Previous track")),
        ("stop_media", tr("Stop")),
        ("volume_mute", tr("Mute all sound")),
        ("volume_up", tr("Volume +")),
        ("volume_down", tr("Volume −")),
    ]


@dataclass(frozen=True)
class ActionSpec:
    id: str
    name: str
    desc: str = ""
    key: bool = False                  # метка KEY: сможет работать без программы (режим key в прошивке)
    stage: Optional[str] = None        # None — доступно сейчас; иначе «Stage 7» и т.п. (уже переведено)

    @property
    def available(self) -> bool:
        return self.stage is None


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    hint: str
    actions: tuple[ActionSpec, ...]


def categories() -> tuple[Category, ...]:
    return (
        Category("kb", tr("Keyboard"), tr("Key presses like on a regular keyboard"), (
            ActionSpec("key_single", tr("Key"), tr("Any key, for example F13"), key=True),
            ActionSpec("key_combo", tr("Key combination"), tr("For example Alt+Tab, Ctrl+Shift+M"), key=True),
            ActionSpec("media_key", tr("Media key"), tr("Pause, volume, next track - for the whole system"),
                       key=True),
            ActionSpec("text_macro", tr("Text macro"),
                       tr("Type a given text: any language, emoji, line breaks")),
            ActionSpec("macro", tr("Macro"), tr("A chain of steps: keys, text, pauses - from the Macros section")),
        )),
        Category("media", tr("Media"), tr("Control the player in a specific app - even if several are playing"), (
            ActionSpec("media_play_pause", tr("Play / pause"), tr("In the chosen app: Spotify, browser...")),
            ActionSpec("media_next", tr("Next track"), tr("In the chosen app")),
            ActionSpec("media_prev", tr("Previous track"), tr("In the chosen app")),
        )),
        Category("audio", tr("Sound"), tr("Volume and mute for each app separately"), (
            ActionSpec("mic_mute", tr("Mute microphone"),
                       tr("The default Windows microphone; a notification tells the new state")),
            ActionSpec("app_mute", tr("Mute app"), tr("For example a browser or a game")),
            ActionSpec("app_volume", tr("App volume"), tr("A step up or down")),
        )),
        Category("obs", tr("OBS"), tr("Via obs-websocket - the connection is set up in Integrations"), (
            ActionSpec("obs_stream", tr("Start / stop stream"), tr("With double-press confirmation")),
            ActionSpec("obs_record", tr("Start / stop recording")),
            ActionSpec("obs_scene", tr("Switch scene"), tr("Pick from the OBS scenes")),
            ActionSpec("obs_source_mute", tr("Mute source"), tr("Microphone, desktop audio...")),
            ActionSpec("obs_source_visible", tr("Show/hide source"), tr("Camera, window capture, game capture...")),
        )),
        Category("discord", tr("Discord"), tr("Via hotkeys assigned in Discord itself"), (
            ActionSpec("discord_mute", tr("Mute microphone"), tr("Hotkey from the Discord settings"), key=True),
            ActionSpec("discord_deafen", tr("Deafen"), tr("Hotkey from the Discord settings"), key=True),
        )),
        Category("svc", tr("Services"), tr("Third-party services - features depend on their API"), (
            ActionSpec("donationalerts", tr("DonationAlerts"),
                       tr("Actions appear after connecting in Integrations"), stage=tr("Stage {n}", n=8)),
            ActionSpec("http", tr("HTTP request"), tr("Send a request to the address of any service with an API")),
        )),
        Category("sys", tr("System"), tr("Programs, links and presets"), (
            ActionSpec("launch", tr("Launch program"), tr("Path to an .exe, .lnk, .bat or any file, and arguments")),
            ActionSpec("open_url", tr("Open link or folder"),
                       tr("A website address, folder or file - opens like a double click")),
            ActionSpec("preset_switch", tr("Switch to preset"), tr("A specific preset")),
            ActionSpec("preset_next", tr("Next preset"), tr("In a loop, in the order of the cards in Presets")),
            ActionSpec("preset_prev", tr("Previous preset"), tr("In a loop, in reverse order")),
        )),
    )


def specs() -> dict[str, ActionSpec]:
    return {spec.id: spec for cat in categories() for spec in cat.actions}


def category_of(action_id: str) -> Category:
    return next(cat for cat in categories() if any(a.id == action_id for a in cat.actions))


def current_action_id(view: ButtonView) -> Optional[str]:
    """Какое действие каталога сейчас у кнопки — чтобы окно открылось на нём."""
    if view.kind == "key":
        if view.is_media_key:
            return "media_key"
        return "key_combo" if len(view.keycaps) > 1 else "key_single"
    if view.kind == "media":
        return {"next": "media_next", "prev": "media_prev"}.get(view.command, "media_play_pause")
    if view.kind == "audio":
        return view.command if view.command in ("mic_mute", "app_mute") else "app_volume"
    if view.kind == "obs":
        return f"obs_{view.command}"
    if view.kind == "text":
        return "text_macro"
    if view.kind == "macro":
        return "macro"
    if view.kind in ("launch", "open"):
        return "launch" if view.kind == "launch" else "open_url"
    if view.kind == "http":
        return "http"
    if view.kind == "preset":
        return {"next": "preset_next", "prev": "preset_prev"}.get(view.preset_target, "preset_switch")
    return None


def build_button(action_id: str, old: dict, data: Optional[dict] = None, current_preset: Optional[str] = None) -> dict:
    """Новая кнопка для config.json из выбранного действия. Подпись, иконка, цвет и прочие поля
    старой кнопки сохраняются; подходящие параметры старого действия — тоже (например, приложение).
    data и current_preset нужны «Переключить на пресет»: по умолчанию — первый пресет, кроме текущего."""
    rest = {k: v for k, v in old.items() if k not in ACTION_FIELDS}
    old_keys = old.get("keys", "") if old.get("action") == "key" else ""
    parts = [p for p in old_keys.split("+") if p.strip()]

    if action_id == "key_single":
        return {"action": "key", "keys": old_keys if len(parts) == 1 else DEFAULT_KEY, **rest}
    if action_id == "key_combo":
        return {"action": "key", "keys": old_keys if len(parts) > 1 else DEFAULT_COMBO, **rest}
    if action_id == "media_key":
        keep = len(parts) == 1 and parts[0].strip().lower() in dict(media_keys())
        return {"action": "key", "keys": old_keys if keep else DEFAULT_MEDIA_KEY, **rest}
    if action_id in ("media_play_pause", "media_next", "media_prev"):
        app = old.get("app") if old.get("action") in ("media", "audio") else DEFAULT_MEDIA_APP
        command = action_id.removeprefix("media_")
        return {"action": "media", "app": app or DEFAULT_MEDIA_APP, "command": command, **rest}
    if action_id.startswith("obs_"):
        command = action_id.removeprefix("obs_")
        result = {"action": "obs", "command": command}
        targets = obs_default_targets()
        if command in targets:
            same = old.get("action") == "obs" and old.get("command") == command
            result["target"] = old.get("target") if same else targets[command]
        return {**result, **rest}
    if action_id == "mic_mute":
        rest.setdefault("icon", "mic_off")
        return {"action": "audio", "command": "mic_mute", **rest}
    if action_id in ("app_mute", "app_volume"):
        app = old.get("app") if old.get("action") in ("media", "audio") else None
        result = {"action": "audio", "command": "app_mute", "app": app or DEFAULT_MEDIA_APP}
        if action_id == "app_volume":
            down = old.get("command") == "volume_down"
            result["command"] = "volume_down" if down else "volume_up"
            result["step"] = old.get("step") or audio.DEFAULT_STEP
        return {**result, **rest}
    if action_id in ("discord_mute", "discord_deafen"):
        mute = action_id == "discord_mute"
        rest.setdefault("icon", "headphones" if mute else "volume_off")
        if not str(rest.get("label", "")).strip():
            rest["label"] = "Discord" if mute else tr("Discord deafen")
        keys = old_keys or (DEFAULT_COMBO if mute else "ctrl+shift+d")
        return {"action": "key", "keys": keys, **rest}
    if action_id == "macro":
        all_macros = macros.ids(data or {})
        old_macro = old.get("macro") if old.get("action") == "macro" else None
        target = old_macro if old_macro in all_macros else (all_macros[0] if all_macros else None)
        if target is None:
            raise ValueError(tr("no macros yet"))
        return {"action": "macro", "macro": target, **rest}
    if action_id == "text_macro":
        text = old.get("text") if old.get("action") == "text" else None
        return {"action": "text", "text": text or tr("Hello!"), **rest}
    if action_id == "launch":
        same = old.get("action") == "launch"
        result = {"action": "launch", "path": old.get("path", "") if same else ""}
        if same and old.get("args"):
            result["args"] = old["args"]
        return {**result, **rest}
    if action_id == "open_url":
        same = old.get("action") == "open"
        return {"action": "open", "target": old.get("target", "") if same else "", **rest}
    if action_id == "http":
        same = old.get("action") == "http"
        result = {"action": "http", "url": (old.get("url") if same else None) or "https://"}   # пустой url конфиг не принимает
        result.update({k: old[k] for k in ("method", "body") if same and old.get(k)})
        return {**result, **rest}
    if action_id in ("preset_next", "preset_prev"):
        return {"action": "preset", "preset": action_id.removeprefix("preset_"), **rest}
    if action_id == "preset_switch":
        ids = presets.ids(data or {})
        old_target = old.get("preset") if old.get("action") == "preset" else None
        if old_target in ids:
            target = old_target
        else:
            target = next((pid for pid in ids if pid != current_preset), current_preset or (ids[0] if ids else None))
        if target is None:
            raise ValueError(tr("no presets to switch to"))
        return {"action": "preset", "preset": target, **rest}
    raise ValueError(tr("action {action_id!r} cannot be assigned yet", action_id=action_id))
