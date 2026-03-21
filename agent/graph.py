from langgraph.constants import START
from langgraph.graph import StateGraph, END
from agent.state import ParkingState
from agent.nodes import scan_receipt, get_next_train, calculate_schedule, generate_message


def build_graph():
    g = StateGraph(ParkingState)

    g.add_node("scan_receipt", scan_receipt)
    g.add_node("get_next_train", get_next_train)
    g.add_node("calculate_schedule", calculate_schedule)
    g.add_node("generate_message", generate_message)

    #adding the edges between these nodes
    g.set_entry_point("scan_receipt")
    g.add_edge("scan_receipt", "get_next_train")
    g.add_edge("get_next_train", "calculate_schedule")
    g.add_edge("calculate_schedule", "generate_message")
    g.add_edge("generate_message", END)

    return g.compile()

parking_agent = build_graph()