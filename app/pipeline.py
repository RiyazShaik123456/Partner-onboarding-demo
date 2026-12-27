"""LangGraph flow: forgery check -> read documents -> apply rules -> decide."""
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import extract, forgery, rules


class State(TypedDict, total=False):
    form: dict
    id_file: bytes
    poa_file: bytes
    submitted: date
    forgery: dict
    identity: dict
    poa: dict
    reasons: list
    decision: str
    official_name: dict
    report: list


def check_forgery(state: State):
    return {"forgery": {name: forgery.check(extract.pdf_text(state[key]))
                        for name, key in (("ID card", "id_file"), ("Proof of address", "poa_file"))}}


def after_forgery(state: State):
    return "reject_forgery" if forgery.FLAGGED & set(state["forgery"].values()) else "read_documents"


def reject_forgery(state: State):
    reason = "We couldn't verify your document."
    return {"reasons": [reason], "decision": "rejected",
            "report": [rules.point("Authenticity", "Document check", "Could not be verified", [reason])]}


def read_documents(state: State):
    return {"identity": extract.read(state["id_file"], "id"),
            "poa": extract.read(state["poa_file"], "poa")}


def apply_rules(state: State):
    unreadable = [rules.point(group, "Readable", "Could not be read",
                              [f"We couldn't read your {name}. Please upload a clearer copy."])
                  for name, key, group in (("ID card", "identity", "ID document"),
                                           ("proof of address", "poa", "Proof of address")) if not state[key]]
    points = unreadable or rules.checks(state["form"], state["identity"], state["poa"], state["submitted"])
    checked = all(value == "clear" for value in state["forgery"].values())
    points = [rules.point("Authenticity", "Forgery check",
                          "No issue flagged (demo check)" if checked else "Not checked in this demo",
                          info=not checked), *points]
    reasons = rules.reasons_from(points)
    if reasons:
        return {"reasons": reasons, "decision": "rejected", "report": points}
    return {"reasons": [], "decision": "onboarded", "report": points,
            "official_name": rules.official_name(state["form"], state["identity"])}


def build():
    graph = StateGraph(State)
    graph.add_node("check_forgery", check_forgery)
    graph.add_node("reject_forgery", reject_forgery)
    graph.add_node("read_documents", read_documents)
    graph.add_node("apply_rules", apply_rules)
    graph.add_edge(START, "check_forgery")
    graph.add_conditional_edges("check_forgery", after_forgery, ["reject_forgery", "read_documents"])
    graph.add_edge("read_documents", "apply_rules")
    graph.add_edge("reject_forgery", END)
    graph.add_edge("apply_rules", END)
    return graph.compile()


GRAPH = build()


def run(form: dict, id_file: bytes, poa_file: bytes, submitted: date) -> State:
    return GRAPH.invoke({"form": form, "id_file": id_file, "poa_file": poa_file, "submitted": submitted})
