"""Pure guidance decisions; no model call, file writes or implicit confirmations."""

import json
from pathlib import Path
from intake import WORK_MODES


CONFIG = json.loads((Path(__file__).resolve().parents[2] / "config/guidance.json").read_text(encoding="utf-8"))
ANSWER_KEYS = set(CONFIG["questions"]) - {"audience"}


def guide(state, payload):
    if not isinstance(payload, dict) or set(payload) - {"intent", "answers", "choices", "requested_features", "skip_questions", "modular"}:
        raise ValueError("Unsupported guidance request")
    previous = next((event["guidance"] for event in reversed(state["history"]) if event["event"] == "guidance"), {})
    plan = state.get('work_plan')
    default_intent = WORK_MODES[plan['workflow']][1] if plan else 'theme'
    resume_intent = previous.get('intent', default_intent)
    if plan and previous.get('work_plan') != plan:
        resume_intent = default_intent
    intent = payload.get("intent", resume_intent)
    if intent not in CONFIG["intents"]:
        raise ValueError("Unknown guidance intent")
    if ((intent in ("edit", "translate") and state["mode"] != intent)
            or (intent == 'html_report' and state['mode'] != 'html')
            or (intent in ("theme", "materials", "discuss") and state["mode"] not in ("create", "html"))):
        raise ValueError("Create a task with the matching mode before using this route")
    if plan and intent not in (default_intent, 'discuss'):
        raise ValueError('Update the saved work plan before changing production intent')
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
    html_content_ready=(intent=='html_report' and plan=={'workflow':'html_report','output':'html'}
                        and state['confirmations'].get('content',{}).get('data',{}).get('engine') in ('operations-html','operations-metrics-html'))
    if not skipped and not html_content_ready and state["stage"] in ("intake", "content"):
        question_ids = [key for key in CONFIG["intents"][intent]["questions"]
                        if not (state["audience"].strip() if key == "audience" else answers.get(key)) and key not in asked][:1]
    options = [{"id": key, **{field: item[field] for field in ("title", "next_action", "availability")}}
               for key, item in CONFIG["features"].items()
               if key in requested or (intent in item["intents"] and state["stage"] in item["stages"] and key not in decisions
                                       and (plan or not item.get('planned_only')))]
    if plan:
        explicit = [option for option in options if option['id'] in requested]
        opportunistic = [option for option in options if option['id'] not in requested]
        options = explicit + opportunistic[:2]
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
    if intent == "discuss":
        result["execution_policy"] = "content_only_no_generation"
    if plan:
        result['work_plan'] = plan
        result['output_readiness'] = {
            'pptx': 'existing_local_adapters',
            'html': 'intent_recorded_formal_report_engine_pending_M5',
            'both': 'pptx_available_html_delivery_pending_M5',
        }[plan['output']]
    ledger = state.get('material_ledger')
    if ledger:
        result['materials'] = {'registered_files': len(ledger['files']),
                               'claims': {status: [claim['id'] for claim in ledger['claims'] if claim['status'] == status]
                                          for status in ('confirmed', 'unverified', 'conflicting')},
                               'gaps': ledger['gaps']}
        if not question_ids and not skipped and state['stage'] in ('intake', 'content'):
            gap = next((item for item in ledger['gaps'] if 'material:' + item['id'] not in asked), None)
            if gap:
                question = {'id': 'material:' + gap['id'], 'text': gap['question']}
                result['questions'].append(question)
                asked.append(question['id'])

    content=state['confirmations'].get('content',{}).get('data',{})
    joint_selected=(state['mode']=='create' and plan=={'workflow':'quick','output':'both'} and content.get('engine')=='operations-metrics-joint')
    if ((intent=='html_report' and plan=={'workflow':'html_report','output':'html'}
            and content.get('engine') in ('operations-html','operations-metrics-html')) or joint_selected):
        design=state['confirmations'].get('design',{}).get('data',{})
        preview=state['confirmations'].get('preview',{}).get('data',{})
        if design.get('engine')!=content.get('engine'):
            route,action='operations_html_design','从已确认方向选择配色/品牌参数；未确认的设计不用于正式生成'
        elif not preview:
            route,action='operations_html_prepare','按已确认数据和设计生成三种网页，真实离线浏览后提供完整预览'
        else:
            binding={'path':preview.get('manifest_path'),'sha256':preview.get('manifest_sha256')}
            generated=any(r.get('capability')==content.get('engine')+':generate' and r.get('status')=='passed'
                          and binding in r.get('outputs',[]) for r in state['runs'].values())
            route,action=('operations_html_qa','核对最终离线包、当前QA及未解决问题；通过后交付') if generated else ('operations_html_generate','复核成功prepare登记和固定ZIP SHA，交付确认过的同一版本')
            if state['status']=='complete':route,action='operations_html_delivery','提供已验版本与限制说明；后续改动建立新版本'
        if content.get('engine')=='operations-metrics-html':route=route.replace('operations_html_','operations_metrics_html_')
        result.update(route=route,next_action=action,output_readiness='explicit_count_html_adapter_available_host_separate',
                      execution_policy='confirmed_source_design_preview_and_qa_required',
                      limits='1—48条整数记录，最多12期间4分组；其他内容保留原HTML规划和引擎选择')
        if content.get('engine')=='operations-metrics-html':
            result['output_readiness']='explicit_amount_ratio_html_adapter_available_host_separate'
            result['limits']='非负金额/分子分母比例，48条/12期间4分组；百分比按样本加权，目标方向明确，零分母未判定'
        if joint_selected:
            result['route']=route.replace('operations_html_','operations_joint_')
            result['output_readiness']='explicit_joint_pptx_html_adapter_available_host_separate'
            result['limits']='金额/分子分母比例同源双稿；原生形状图未绑定Excel；非通用HTML转PPT'
            result['next_action']={'operations_joint_design':'确认同源PPT和网页共用的配色、品牌与封面','operations_joint_prepare':'生成原生PPT与三个网页，真实浏览器和PowerPoint通过后提供双产物完整预览','operations_joint_generate':'校验登记成功prepare和固定联合ZIP SHA，原样交付批准版本','operations_joint_qa':'检查同一最终包的网页和PPT检查证据，保存联合QA再交付','operations_joint_delivery':'提供已验同源双稿及各自限制；修改另建版本'}[result['route']]
        # Content is already explicitly confirmed; do not reopen generic planning questions.
        result['questions']=[q for q in result['questions'] if q['id'].startswith('material:')]

    if intent in ('theme', 'materials') and ("modular" in payload or decisions.get("modular_ui")=="accepted" or "modular_ui" in requested):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from modular_ui.advice import advise
        modular_payload=dict(payload.get("modular",{}))
        if choices.get("modular_ui")=="accepted" or "modular_ui" in requested:modular_payload["requested"]=True
        if skipped:modular_payload["skip_questions"]=True
        advice=advise(state,modular_payload,previous.get("modular"),previous.get("asked",[]),question_budget=0 if result['questions'] or skipped else 1,decisions_override=decisions)
        result["modular"]=advice;result["questions"]+=advice["questions"]
    return result
