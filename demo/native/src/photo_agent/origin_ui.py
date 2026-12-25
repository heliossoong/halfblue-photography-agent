"""Shared departure-place editor for the landing and conversation composers."""
from html import escape

import streamlit as st
from .origin_places import OriginPlace, search_local_origins


def draft_origin(location_key: str, location: str) -> OriginPlace | None:
    place = st.session_state.get(f"origin_place_{location_key}")
    return place if place and place.name == location.strip() else None



@st.fragment
def render_origin_editor(location_key: str, initial: str, saved: OriginPlace | None, *,
                         open_panel: bool, disabled: bool) -> str:
    state = st.session_state
    place_key = f"origin_place_{location_key}"
    request_key = f"origin_search_{location_key}"
    cache_key = f"origin_matches_{location_key}"
    if location_key not in state:
        state[place_key] = saved
        state.pop(request_key, None)
        state.pop(cache_key, None)

    def edit():
        if draft_origin(location_key, state[location_key]) is None:
            state.pop(place_key, None)
        state[request_key] = state[location_key].strip()

    def search():
        edit()
        if (cached := state.get(cache_key)) and cached[2]:
            state.pop(cache_key)

    def choose(place: OriginPlace):
        state[place_key] = place
        state.pop(request_key, None)
        state[location_key] = place.name

    with st.container(key="origin_editor", gap=None):
        with st.container(key="origin_field", gap=None):
            location = st.text_input(
                "出发地点", value=initial, key=location_key, icon=":material/location_on:",
                placeholder="输入地点或地标", autocomplete="off", live="350ms", disabled=disabled, on_change=edit,
            )
            if open_panel:
                st.button("搜索本地地点", key=f"origin_search_button_{location_key}", icon=":material/search:",
                          type="tertiary", disabled=disabled, on_click=search)
        query = location.strip()
        if open_panel and not disabled and query and state.get(request_key) == query:
            with st.container(key="origin_status", gap="xxsmall"):
                st.html(f'<span hidden data-origin-query="{escape(query, quote=True)}"></span>')
                cached = state.get(cache_key)
                if cached is None or cached[0] != query:
                    cached = (query, search_local_origins(query), False)
                    state[cache_key] = cached
                _, places, unavailable = cached
                if places:
                    st.caption("[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · ODbL 1.0")
                    with st.container(key="origin_matches", gap=None):
                        for place in places:
                            address = place.address if place.address != "深圳市" else ""
                            label = f"{place.name}\n\n{address}" if address else place.name
                            st.button(label, key=f"{location_key}_{place.place_id}", type="tertiary",
                                      width="stretch", on_click=choose, args=(place,))
                else:
                    st.caption("实时地图暂不可用，演示不会更改计划。" if unavailable
                               else "未找到匹配地点，演示不会更改计划。")
    return location
