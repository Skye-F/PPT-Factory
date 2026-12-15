"""Pure guidance decisions; no model call, file writes or implicit confirmations."""

import json
from pathlib import Path


CONFIG = json.loads((Path(__file__).resolve().parents[2] / "config/guidance.json").read_text(encoding="utf-8"))
ANSWER_KEYS = set(CONFIG["questions"]) - {"audience"}


def guide(state, payload):
    if not isinstance(payload, dict) or set(payload) - {"intent", "answers", "choices", "requested_features", "skip_questions", "modular"}:
        raise ValueError("Unsupported guidance request")
    previous = next((event["guidance"] for event in reversed(state["history"]) if event["event"] == "guidance"), {})
    intent = payload.get("intent", previous.get("intent", "theme"))
    if intent not in CONFIG["intents"]:
        raise ValueError("Unknown guidance intent")
    if ((intent in ("edit", "translate") and state["mode"] != intent)
            or (intent in ("theme", "materials") and state["mode"] not in ("create", "html"))):
        raise ValueError("Create a task with the matching mode before using this route")
    answers = dict(previous.get("answers", {}))
    new_answers = payload.get("answers", {})
    if not isinstance(new_answers, dict) or set(new_answers) - ANSWER_KEYS:
        raise ValueError("Unknown answer fields; audience and goal use task update")
    if any(not isinstance(value, str) or not value.strip() for value in new_answers.values()):
        raise ValueError("Answers must be nonempty strings")
    answers.update(new_answers)
    decisions = dict(previous.get("decisions", {}))
    choices = payload.get("choices", {})
    if not isinstance(choices, dict) or set(choices) - set(CONFIG["features"]):
        raise ValueError("Unknown feature choices")
    if any(value not in ("accepted", "declined", "skipped") for value in choices.values()):
        raise ValueError("Unsupported feature decision")
    decisions.update(choices)
    requested = payload.get("requested_features", [])
    if not isinstance(requested, list) or any(item not in CONFIG["features"] for item in requested):
        raise ValueError("Unknown requested feature")
    asked = list(previous.get("asked", []))
    if not isinstance(payload.get("skip_questions", False), bool):
        raise ValueError("skip_questions must be boolean")
    skipped = payload.get("skip_questions", previous.get("questions_skipped", False))
    question_ids = []
    if not skipped and state["stage"] in ("intake", "content"):
        question_ids = [key for key in CONFIG["intents"][intent]["questions"]
                        if not (state["audience"].strip() if key == "audience" else answers.get(key)) and key not in asked][:1]
    options = [{"id": key, **{field: item[field] for field in ("title", "next_action", "availability")}}
               for key, item in CONFIG["features"].items()
               if key in requested or (intent in item["intents"] and state["stage"] in item["stages"] and key not in decisions)]
    for option in options:
        decisions.setdefault(option["id"], "offered")
    asked.extend(question_ids)
    result = {"intent": intent, "route": CONFIG["intents"][intent]["route"], "answers": answers,
            "decisions": decisions, "asked": asked, "questions_skipped": skipped,
            "questions": [{"id": key, "text": CONFIG["questions"][key]} for key in question_ids],
            "options": options, "requested_features": requested,
            "missing_answers": [key for key in CONFIG["intents"][intent]["questions"]
                                if not (state["audience"].strip() if key == "audience" else answers.get(key))],
            "confirmation_policy": "Feature choices never confirm content, design or preview"}

    if "modular" in payload or decisions.get("modular_ui")=="accepted" or "modular_ui" in requested:
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from modular_ui.advice import advise
        modular_payload=dict(payload.get("modular",{}))
        if choices.get("modular_ui")=="accepted" or "modular_ui" in requested:modular_payload["requested"]=True
        if skipped:modular_payload["skip_questions"]=True
        advice=advise(state,modular_payload,previous.get("modular"),previous.get("asked",[]),question_budget=0 if question_ids or skipped else 1,decisions_override=decisions)
        result["modular"]=advice;result["questions"]+=advice["questions"]
    return result
