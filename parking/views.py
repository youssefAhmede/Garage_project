import json
from datetime import datetime, timezone
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

# ========= In-memory demo store (no DB) =========
MAX_LOG = 80  # آخر 80 حدث فقط (غيّرها براحتك)

CURRENT_STATE = {
    "spot1": False,
    "spot2": False,
    "spot3": False,
    "entryGate": "closed",
    "exitGate": "closed",
    "lastEvent": "none",

    # إضافات جديدة
    "freeSlots": 3,
    "traffic": {
        "entry": "red",  # red/green
        "exit": "red"
    },
    "eventLog": []  # list of events (latest first)
}


def _utc_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _compute_free_slots(state: dict) -> int:
    spots = [state.get("spot1", False), state.get("spot2", False), state.get("spot3", False)]
    # spot=True يعني CAR
    return sum(1 for s in spots if not s)


def _compute_traffic(state: dict) -> dict:
    """
    Entry:
      green if freeSlots > 0 else red
    Exit:
      green if any car in spots else red
    """
    free_slots = state.get("freeSlots", 0)
    any_car = bool(state.get("spot1") or state.get("spot2") or state.get("spot3"))

    return {
        "entry": "green" if free_slots > 0 else "red",
        "exit": "green" if any_car else "red",
    }


def _push_event(state: dict, payload: dict):
    """
    يبني event من الـ payload ويحطه في eventLog
    """
    event = {
        "ts": payload.get("ts") or _utc_iso(),            # وقت الحدث
        "event": payload.get("lastEvent", "unknown"),     # اسم الحدث
        "reason": payload.get("reason"),                  # سبب (اختياري)
        "spot1": state["spot1"],
        "spot2": state["spot2"],
        "spot3": state["spot3"],
        "freeSlots": state["freeSlots"],
        "entryGate": state["entryGate"],
        "exitGate": state["exitGate"],
    }

    # (اختياري) ضيف أي أرقام عدادات لو ESP32 بعتها
    for key in ("entries", "exits", "carsInside"):
        if key in payload:
            event[key] = payload[key]

    state["eventLog"].insert(0, event)
    if len(state["eventLog"]) > MAX_LOG:
        state["eventLog"] = state["eventLog"][:MAX_LOG]


def api_state(request):
    return JsonResponse(CURRENT_STATE)


def dashboard(request):
    return render(request, "parking/dashboard.html", {"state": CURRENT_STATE})


@csrf_exempt
def api_update(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST only"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "invalid JSON"}, status=400)

    # 1) تحديث الحالة الأساسية
    for k in ("spot1", "spot2", "spot3", "entryGate", "exitGate", "lastEvent"):
        if k in data:
            CURRENT_STATE[k] = data[k]

    # 2) حساب freeSlots + traffic تلقائيًا (حتى لو ESP32 مش بيبعتهم)
    CURRENT_STATE["freeSlots"] = _compute_free_slots(CURRENT_STATE)
    CURRENT_STATE["traffic"] = _compute_traffic(CURRENT_STATE)

    # 3) Event log: نسجّل الحدث مع Snapshot للحالة
    _push_event(CURRENT_STATE, data)

    # 4) بث للويب عبر Channels
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        "parking_group",
        {"type": "parking_update", "data": CURRENT_STATE},
    )

    return JsonResponse({"ok": True, "state": CURRENT_STATE})
