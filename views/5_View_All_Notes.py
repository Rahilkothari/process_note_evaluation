import os
import streamlit as st
from models.database import SessionLocal, get_db, ProcessNote, ProcessSection
from sqlalchemy.orm import Session
import pandas as pd


from core.ui_utils import inject_custom_css, render_mermaid_flowchart


st.title("View All Process Notes")
st.markdown("Read-only access to all process notes in the system.")

db: Session = SessionLocal()
try:

    current_role = st.session_state.get("current_user_role", "creator")
    current_user_id = st.session_state.get("current_user_id")

    @st.cache_data(ttl=60)
    def get_all_notes_metadata(_db: Session, role: str, user_id: int):
        query = _db.query(ProcessNote.id, ProcessNote.process_name, ProcessNote.version, ProcessNote.status)
        user_email = (st.session_state.get("synced_user_email") or "").lower()
        if role == "admin":
            notes = query.all()
        elif role == "reviewer":
            notes = query.filter(ProcessNote.status.in_(["UNDER_REVIEW", "APPROVED"])).all()
        elif "ashwathi" in user_email:
            from sqlalchemy import or_
            notes = query.filter(or_(ProcessNote.created_by == user_id, ProcessNote.team.ilike("%volunteer%"))).all()
        else:
            notes = query.filter(ProcessNote.created_by == user_id).all()

        return [{"id": n.id, "process_name": n.process_name, "version": n.version, "status": n.status} for n in notes]

    notes_meta = get_all_notes_metadata(db, current_role, current_user_id)

    if not notes_meta:
        st.info("No process notes found in the database.")
        st.stop()

    def on_view_type_change():
        st.session_state.selected_note_id = None

    if "view_type_radio" not in st.session_state:
        st.session_state.view_type_radio = "Active Notes"

    view_type = st.radio("Show", ["Active Notes", "Archived Notes"], horizontal=True, key="view_type_radio", on_change=on_view_type_change)

    if view_type == "Active Notes":
        filtered_meta = [n for n in notes_meta if n['status'] != "ARCHIVED"]
    else:
        filtered_meta = [n for n in notes_meta if n['status'] == "ARCHIVED"]

    if not filtered_meta:
        st.info(f"No {view_type.lower()} found.")
        st.stop()

    note_options = {f"[{n['id']}] {n['process_name']} (v{n['version']}) - {n['status'].replace('_', ' ')}": n['id'] for n in filtered_meta}

    # Sync widget state with selected_note_id
    if "selected_note_id" in st.session_state:
        for key, note_id in note_options.items():
            if note_id == st.session_state.selected_note_id:
                st.session_state.view_selectbox = key
                break

    def on_view_note_change():
        selected_str = st.session_state.view_selectbox
        st.session_state.selected_note_id = note_options[selected_str]

    selected = st.selectbox(
        "Select Process Note to View",
        list(note_options.keys()),
        key="view_selectbox",
        on_change=on_view_note_change
    )
    selected_id = note_options[selected]

    current_note = db.query(ProcessNote).filter(ProcessNote.id == selected_id).first()
    st.session_state.selected_note_id = current_note.id

    st.markdown("<hr>", unsafe_allow_html=True)

    # Determine badge class based on status
    status_class = "badge-draft"
    if current_note.status == "APPROVED": status_class = "badge-pass"
    elif current_note.status == "WARNING": status_class = "badge-warning"
    elif current_note.status == "NEEDS_REVISION": status_class = "badge-fail"
    elif current_note.status == "UNDER_REVIEW": status_class = "badge-review"

    st.markdown(f"### {current_note.process_name}")
    st.markdown(f"**Status:** <span class='badge {status_class}'>{current_note.status.replace('_', ' ')}</span>", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

    st.markdown("### Export")
    from services.export_service import generate_docx

    @st.cache_data(show_spinner=False)
    def get_cached_docx(note_id, updated_at_str, _note):
        return generate_docx(_note).getvalue()

    docx_data = get_cached_docx(current_note.id, str(current_note.updated_at), current_note)
    st.download_button("Export as Word (.docx)", data=docx_data, file_name=f"{current_note.process_name}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    st.markdown("<br>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        st.write(f"**Team:** {current_note.team}")
        st.write(f"**Version:** {current_note.version}")
        st.write(f"**Effective Date:** {current_note.effective_date}")
        st.write(f"**Next Review:** {current_note.next_review_date}")
    with col2:
        st.write(f"**Owner:** {current_note.process_owner}")
        st.write(f"**Champion:** {current_note.process_champion}")
        st.write(f"**Reviewer:** {current_note.process_reviewer}")
        st.write(f"**Approver:** {current_note.process_approver}")

    st.markdown("<br><hr>", unsafe_allow_html=True)
    st.subheader("Process Details")

    if not current_note.sections:
        st.info("No sections have been filled for this process note yet, showing blank template.")

    @st.cache_data
    def load_sections_config():
        import yaml
        try:
            with open("config/sections.yaml", "r") as f:
                return yaml.safe_load(f).get("sections", [])
        except Exception:
            return []

    sections_config = load_sections_config()

    filled_sections = {s.section_id: s for s in current_note.sections}

    for sec_def in sections_config:
        sec_id = sec_def.get("id")
        sec_name = sec_def.get("name")
        st.markdown(f"#### Section {sec_id}: {sec_name}")

        if sec_id in filled_sections:
            s = filled_sections[sec_id]
            if s.content:
                if "flowchart" in s.content or "graph TD" in s.content:
                    render_mermaid_flowchart(s.content)
                elif s.content.endswith(('.png', '.jpg', '.jpeg')):
                    img_path = os.path.join("uploads", s.content)
                    if os.path.exists(img_path):
                        st.image(img_path, caption=s.content, use_container_width=True)
                    else:
                        st.info(f"Uploaded diagram: {s.content}")
                else:
                    from config.guided_questions import clean_heading_hashes
                    st.write(clean_heading_hashes(s.content, sec_id, sec_name))
            elif s.structured_data:
                df = pd.DataFrame(s.structured_data)
                df.index = df.index + 1
                st.dataframe(df, use_container_width=True)
            else:
                st.info("Section saved but empty.")
        else:
            st.info("Not filled.")
        st.markdown("<br>", unsafe_allow_html=True)

finally:
    db.close()
