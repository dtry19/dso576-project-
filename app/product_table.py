"""Product table with directly scrollable names and native row selection."""
from pathlib import Path
import streamlit as st
from streamlit.components.v2 import component

HERE = Path(__file__).resolve().parent
_table = component('appliance_product_table', html='<div class="product-table-root"></div>',
                   css=(HERE/'product_table.css').read_text(),
                   js=(HERE/'product_table.js').read_text(), isolate_styles=False)


def render_product_table(rows, *, key, concern_selected=False):
    options = [row['Product ID'] for row in rows]
    current = st.session_state.get(key, {})
    selected = current.get('selected_parent') if hasattr(current, 'get') else getattr(current, 'selected_parent', None)
    selected = selected if selected in options else None
    columns = ['Product', 'Reviews', 'Low-rated', 'Concern reviews' if concern_selected else 'Reviews to check', 'Priority']
    def selection_changed():
        state = st.session_state.get(key, {})
        value = state.get('selected_parent')
        st.session_state['parent'] = value if value in options else None
    result = _table(data={'rows': rows, 'columns': columns, 'selected': selected},
                    default={'selected_parent': selected}, key=key,
                    on_selected_parent_change=selection_changed, height='content')
    value = result.selected_parent
    return value if value in options else selected
