"""Simulate the custom table's selected-product message in server-side tests."""
import json
from streamlit.components.v2.bidi_component.state import ComponentResult


def choose_product(app, index=0):
    component = app.get('bidi_component')[0]
    data = json.loads(component.proto.json)
    parent = data['rows'][index]['Product ID'] if index is not None else None
    key = 'overview_ranking_' + component.proto.id.split('-overview_ranking_', 1)[1]
    app.session_state[key] = ComponentResult(state_vals={'selected_parent': parent})
    app.run()
    return parent
