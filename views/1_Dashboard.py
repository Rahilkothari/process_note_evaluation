import streamlit as st
from models.database import SessionLocal, get_db, ProcessNote, ValidationRun
from sqlalchemy.orm import Session
from sqlalchemy import func
import pandas as pd


from core.ui_utils import inject_custom_css
from core.ui_utils import inject_custom_css


st.title("Process Note Dashboard")

current_role = st.session_state.get("current_user_role", "creator")
current_user_id = st.session_state.get("current_user_id")

if current_role == "creator":
    st.markdown("""
    <div style="background: linear-gradient(135deg, #F8FAFC 0%, #F1F5F9 100%); border: 1px solid #CBD5E1; border-left: 4px solid #4F46E5; padding: 16px 20px; border-radius: 10px; margin-bottom: 24px;">
        <h4 style="color: #1E293B; margin-top: 0; margin-bottom: 6px; font-weight: 700;">👋 Quick Guide to Process Notes</h4>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin-top: 10px;">
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #4338CA; font-size: 13.5px; margin-bottom: 3px;">1. Interactive Co-pilot Drafting</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Fill the 22 standardized sections using guided drawers with smart cross-section auto-fills.</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #0284C7; font-size: 13.5px; margin-bottom: 3px;">2. AI Quality & Governance Audit</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Audit your draft with AI to catch gaps against Business Excellence rules before submission.</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #16A34A; font-size: 13.5px; margin-bottom: 3px;">3. Multi-Stakeholder Sign-Off</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Submit for reviewer review, address feedback, and export finalized institutional Word notes.</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
elif current_role in ["reviewer", "admin"]:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #F8FAFC 0%, #FAF5FF 100%); border: 1px solid #E9D5FF; border-left: 4px solid #9333EA; padding: 16px 20px; border-radius: 10px; margin-bottom: 24px;">
        <h4 style="color: #581C87; margin-top: 0; margin-bottom: 6px; font-weight: 700;">👋 Reviewer & Governance Dashboard</h4>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin-top: 10px;">
            <div style="background: #FFFFFF; border: 1px solid #F3E8FF; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #7E22CE; font-size: 13.5px; margin-bottom: 3px;">1. Quality & BE Verification</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Inspect automated AI governance scores and critical findings across all 22 sections.</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #F3E8FF; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #0284C7; font-size: 13.5px; margin-bottom: 3px;">2. Section-by-Section Audit</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Examine structured tables, RACI ownership, and BPMN flowcharts with in-line reviewer remarks.</div>
            </div>
            <div style="background: #FFFFFF; border: 1px solid #F3E8FF; border-radius: 8px; padding: 12px 14px;">
                <div style="font-weight: 700; color: #16A34A; font-size: 13.5px; margin-bottom: 3px;">3. Managerial Sign-Off</div>
                <div style="color: #475569; font-size: 12.5px; line-height: 1.4;">Grant formal approval to ingest into institutional knowledge base or request structured revisions.</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

db: Session = SessionLocal()
try:

    @st.cache_data(ttl=60)
    def get_dashboard_stats(_db: Session, current_role: str, current_user_id: int):
        user_email = (st.session_state.get("synced_user_email") or "").lower()
        if current_role == "admin":
            base_query = _db.query(ProcessNote)
        elif current_role == "reviewer":
            base_query = _db.query(ProcessNote).filter(ProcessNote.status.in_(["UNDER_REVIEW", "APPROVED"]))
        elif "ashwathi" in user_email:
            from sqlalchemy import or_
            base_query = _db.query(ProcessNote).filter(or_(ProcessNote.created_by == current_user_id, ProcessNote.team.ilike("%volunteer%")))
        else:
            base_query = _db.query(ProcessNote).filter(ProcessNote.created_by == current_user_id)

        # Single aggregate query grouped by status to minimize Supabase round-trips
        status_data = dict(base_query.with_entities(ProcessNote.status, func.count(ProcessNote.id)).group_by(ProcessNote.status).all())
        drafts = status_data.get("DRAFT", 0)
        needs_revision = status_data.get("NEEDS_REVISION", 0)
        warning = status_data.get("WARNING", 0)
        pass_notes = status_data.get("PASS", 0)
        under_review = status_data.get("UNDER_REVIEW", 0)
        approved = status_data.get("APPROVED", 0)
        total_notes = sum(status_data.values())

        avg_query = _db.query(func.avg(ValidationRun.overall_score)).join(ProcessNote, ValidationRun.process_note_id == ProcessNote.id)
        if current_role == "admin":
            pass
        elif current_role == "reviewer":
            avg_query = avg_query.filter(ProcessNote.status.in_(["UNDER_REVIEW", "APPROVED"]))
        elif "ashwathi" in user_email:
            from sqlalchemy import or_
            avg_query = avg_query.filter(or_(ProcessNote.created_by == current_user_id, ProcessNote.team.ilike("%volunteer%")))
        else:
            avg_query = avg_query.filter(ProcessNote.created_by == current_user_id)
        avg_score = avg_query.scalar() or 0.0

        return total_notes, drafts, needs_revision, warning, pass_notes, under_review, approved, avg_score

    @st.cache_data(ttl=60)
    def get_dashboard_notes(_db: Session, current_role: str, current_user_id: int, status_filter: str):
        user_email = (st.session_state.get("synced_user_email") or "").lower()
        if current_role == "admin":
            base_query = _db.query(ProcessNote.id, ProcessNote.process_name, ProcessNote.version, ProcessNote.team, ProcessNote.status, ProcessNote.updated_at)
        elif current_role == "reviewer":
            base_query = _db.query(ProcessNote.id, ProcessNote.process_name, ProcessNote.version, ProcessNote.team, ProcessNote.status, ProcessNote.updated_at).filter(ProcessNote.status.in_(["UNDER_REVIEW", "APPROVED"]))
        elif "ashwathi" in user_email:
            from sqlalchemy import or_
            base_query = _db.query(ProcessNote.id, ProcessNote.process_name, ProcessNote.version, ProcessNote.team, ProcessNote.status, ProcessNote.updated_at).filter(or_(ProcessNote.created_by == current_user_id, ProcessNote.team.ilike("%volunteer%")))
        else:
            base_query = _db.query(ProcessNote.id, ProcessNote.process_name, ProcessNote.version, ProcessNote.team, ProcessNote.status, ProcessNote.updated_at).filter(ProcessNote.created_by == current_user_id)

        if status_filter != "All":
            if status_filter == "ACTIVE_DRAFTS":
                base_query = base_query.filter(ProcessNote.status.in_(["DRAFT", "NEEDS_REVISION", "WARNING", "PASS"]))
            else:
                base_query = base_query.filter(ProcessNote.status == status_filter)
        else:
            base_query = base_query.filter(ProcessNote.status != "ARCHIVED")

        notes = base_query.order_by(ProcessNote.updated_at.desc()).all()
        return [{"id": n.id, "process_name": n.process_name, "version": n.version, "team": n.team, "status": n.status, "updated_at": n.updated_at} for n in notes]

    @st.cache_data(ttl=60)
    def get_dashboard_users(_db: Session):
        from models.database import User
        users = _db.query(User.id, User.email, User.role).all()
        return [{"id": u.id, "email": u.email, "role": u.role} for u in users]

    total_notes, drafts, needs_revision, warning, pass_notes, under_review, approved, avg_score = get_dashboard_stats(db, current_role, current_user_id)

    query_status = st.query_params.get("status", "All")
    status_options = ["All", "ACTIVE_DRAFTS", "UNDER_REVIEW", "APPROVED", "ARCHIVED"]
    if current_role == "reviewer":
        status_options = ["All", "UNDER_REVIEW", "APPROVED", "ARCHIVED"]

    default_idx = status_options.index(query_status) if query_status in status_options else 0

    st.markdown("<br>", unsafe_allow_html=True)

    def render_metric_tile(title, value):
        html = f"""
        <div style="background-color: #FFFFFF; border: 1px solid #E2E8F0; padding: 20px 24px; border-radius: 12px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.02); display: flex; flex-direction: column; justify-content: center;">
            <div style="color: #64748B; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; font-family: 'Inter', sans-serif;">{title}</div>
            <div style="color: #0F172A; font-family: 'Outfit', sans-serif; font-weight: 700; font-size: 32px; margin-top: 4px;">{value}</div>
        </div>
        """
        st.markdown(html, unsafe_allow_html=True)

    if current_role == "creator":
        col1, col2, col3 = st.columns(3)
        with col1:
            render_metric_tile("Total Notes", total_notes)
            st.markdown("<br>", unsafe_allow_html=True)
            render_metric_tile("Under Review", under_review)
        with col2:
            render_metric_tile("Active Drafts", drafts + needs_revision + warning + pass_notes)
            st.markdown("<br>", unsafe_allow_html=True)
            render_metric_tile("Approved", approved)
        with col3:
            render_metric_tile("Average Quality Score", f"{avg_score:.1f}%")
    else:
        col1, col2, col3 = st.columns(3)
        with col1:
            render_metric_tile("Total Notes", total_notes)
            st.markdown("<br>", unsafe_allow_html=True)
            render_metric_tile("Average Quality Score", f"{avg_score:.1f}%")
        with col2:
            render_metric_tile("Under Review", under_review)
        with col3:
            render_metric_tile("Approved", approved)

    st.markdown("<br><hr><br>", unsafe_allow_html=True)
    col_title, col_filter = st.columns([1, 1])
    with col_title:
        st.subheader("Process Notes")
    with col_filter:
        status_filter = st.selectbox("Filter by Status", status_options, index=default_idx, label_visibility="collapsed", format_func=lambda x: x.replace('_', ' ').title() if x != "All" else "All")

    recent_notes = get_dashboard_notes(db, current_role, current_user_id, status_filter)

    if recent_notes:
        if current_role == "admin":
            hcol1, hcol2, hcol3, hcol4, hcol5 = st.columns([3, 2, 2, 2, 1])
            with hcol1: st.markdown("**Process Name**")
            with hcol2: st.markdown("**Team**")
            with hcol3: st.markdown("**Status**")
            with hcol4: st.markdown("**Last Updated**")
            with hcol5: st.markdown("**Action**")
        else:
            hcol1, hcol2, hcol3, hcol4 = st.columns([3, 2, 2, 2])
            with hcol1: st.markdown("**Process Name**")
            with hcol2: st.markdown("**Team**")
            with hcol3: st.markdown("**Status**")
            with hcol4: st.markdown("**Last Updated**")
        st.markdown("<hr style='margin: 0.5em 0;'>", unsafe_allow_html=True)

        for note in recent_notes:
            if current_role == "admin":
                col1, col2, col3, col4, col5 = st.columns([3, 2, 2, 2, 1])
            else:
                col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
            with col1:
                if st.button(f"{note['process_name']} (v{note['version']})", key=f"btn_{note['id']}", use_container_width=True):
                    st.session_state.selected_note_id = note['id']
                    if current_role == "creator" and note['status'] in ["DRAFT", "NEEDS_REVISION", "WARNING", "PASS"]:
                        st.session_state.action_radio = "Edit Existing Process Note"
                        st.session_state.selected_note_key = f"[{note['id']}] {note['process_name']} (v{note['version']}) - {note['status']}"
                        st.switch_page("views/2_Create_Process.py")
                    elif current_role in ["reviewer", "admin"] and note['status'] == "UNDER_REVIEW":
                        st.switch_page("views/4_Review.py")
                    else:
                        if note['status'] == 'ARCHIVED':
                            st.session_state.view_type_radio = "Archived Notes"
                        else:
                            st.session_state.view_type_radio = "Active Notes"
                        st.switch_page("views/5_View_All_Notes.py")
            with col2:
                st.markdown(f"<div style='padding-top: 8px;'>{note['team']}</div>", unsafe_allow_html=True)
            with col3:
                st.markdown(f"<div style='padding-top: 8px;'>{note['status'].replace('_', ' ')}</div>", unsafe_allow_html=True)
            with col4:
                st.markdown(f"<div style='padding-top: 8px;'>{note['updated_at'].strftime('%Y-%m-%d %H:%M')}</div>", unsafe_allow_html=True)
            if current_role == "admin":
                with col5:
                    if st.button("🗑️", key=f"del_note_{note['id']}", help=f"Delete {note['process_name']} (v{note['version']})"):
                        try:
                            from models.database import Notification
                            db.query(Notification).filter(Notification.process_note_id == note['id']).delete()
                            target_note = db.query(ProcessNote).filter(ProcessNote.id == note['id']).first()
                            if target_note:
                                db.delete(target_note)
                                db.commit()
                                st.cache_data.clear()
                                st.rerun()
                        except Exception as e:
                            db.rollback()
                            st.error(f"Failed to delete note: {e}")
            st.markdown("<hr style='margin: 0.5em 0; border-color: #F1F5F9;'>", unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div style="text-align: center; padding: 48px; background-color: #FFFFFF; border-radius: 12px; border: 1px dashed #CBD5E1; margin-top: 24px;">
            <h3 style="color: #64748B; margin-bottom: 8px;">No Process Notes Found</h3>
            <p style="color: #94A3B8; font-size: 15px; margin-bottom: 24px;">No process notes match the selected filter ({status_filter}).</p>
        </div>
        """, unsafe_allow_html=True)

    if current_role == "admin":
        st.markdown("<br><hr><br>", unsafe_allow_html=True)
        st.subheader("Admin: User Management")
        from models.database import User
        users_meta = get_dashboard_users(db)
        user_options = {f"{u['email']} ({u['role']})": u['id'] for u in users_meta}
        selected_user_key = st.selectbox("Select User", list(user_options.keys()))
        new_role = st.selectbox("New Role", ["creator", "reviewer", "admin"])
        col_u1, col_u2 = st.columns([1, 1])
        with col_u1:
            if st.button("Update Role", use_container_width=True):
                target_user = db.query(User).filter(User.id == user_options[selected_user_key]).first()
                if target_user:
                    target_user.role = new_role
                    db.commit()
                    st.cache_data.clear()
                    st.success(f"Updated {target_user.email} to {new_role}")
        with col_u2:
            if st.button("🗑️ Delete Selected User", use_container_width=True):
                target_uid = user_options[selected_user_key]
                if target_uid == current_user_id:
                    st.error("You cannot delete your own active Admin account.")
                else:
                    from models.database import Notification
                    db.query(ProcessNote).filter(ProcessNote.created_by == target_uid).update({"created_by": None})
                    db.query(Notification).filter(Notification.user_id == target_uid).delete()
                    target_user = db.query(User).filter(User.id == target_uid).first()
                    if target_user:
                        db.delete(target_user)
                        db.commit()
                        st.cache_data.clear()
                        st.success(f"Deleted user {target_user.email} (all process notes preserved).")
                        st.rerun()

finally:
    db.close()
