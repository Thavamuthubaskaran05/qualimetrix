import pytest
from fastapi import HTTPException

from app.auth.permissions import CurrentUser, require_manager, require_person_detail_scope, require_person_list_scope


def _user(role, employee_id="emp_0001", squad="Atlas"):
    return CurrentUser(employee_id=employee_id, role=role, squad=squad, person_id=1)


class TestListScope:
    def test_member_forced_to_own_employee_id(self):
        current = _user("member", employee_id="emp_0005")
        emp_filter, squad_filter = require_person_list_scope(current, requested_employee_id="emp_0099", requested_squad=None)
        assert emp_filter == "emp_0005"

    def test_squad_lead_can_view_own_squad(self):
        current = _user("squad_lead", squad="Nimbus")
        emp_filter, squad_filter = require_person_list_scope(current, requested_employee_id=None, requested_squad="Nimbus")
        assert squad_filter == "Nimbus"

    def test_squad_lead_forbidden_outside_own_squad(self):
        current = _user("squad_lead", squad="Nimbus")
        with pytest.raises(HTTPException) as exc:
            require_person_list_scope(current, requested_employee_id=None, requested_squad="Atlas")
        assert exc.value.status_code == 403

    def test_manager_unrestricted(self):
        current = _user("manager")
        emp_filter, squad_filter = require_person_list_scope(current, requested_employee_id="emp_0099", requested_squad="Vertex")
        assert emp_filter == "emp_0099"
        assert squad_filter == "Vertex"

    def test_leadership_forbidden_from_list(self):
        current = _user("leadership")
        with pytest.raises(HTTPException) as exc:
            require_person_list_scope(current, requested_employee_id=None, requested_squad=None)
        assert exc.value.status_code == 403


class TestDetailScope:
    def test_member_calling_for_someone_else_gets_403(self):
        current = _user("member", employee_id="emp_0005")
        with pytest.raises(HTTPException) as exc:
            require_person_detail_scope(current, target_employee_id="emp_0099", target_squad="Atlas")
        assert exc.value.status_code == 403

    def test_member_calling_for_self_ok(self):
        current = _user("member", employee_id="emp_0005")
        require_person_detail_scope(current, target_employee_id="emp_0005", target_squad="Atlas")  # no raise

    def test_squad_lead_outside_squad_gets_403(self):
        current = _user("squad_lead", squad="Nimbus")
        with pytest.raises(HTTPException) as exc:
            require_person_detail_scope(current, target_employee_id="emp_0099", target_squad="Atlas")
        assert exc.value.status_code == 403

    def test_leadership_always_403(self):
        current = _user("leadership")
        with pytest.raises(HTTPException) as exc:
            require_person_detail_scope(current, target_employee_id="emp_0001", target_squad="Atlas")
        assert exc.value.status_code == 403

    def test_manager_unrestricted(self):
        current = _user("manager")
        require_person_detail_scope(current, target_employee_id="emp_0099", target_squad="Vertex")  # no raise


class TestRequireManager:
    """Gate on POST /sync (app/routers/sync.py) — only manager may trigger
    an integration sync; every other role gets 403."""

    def test_manager_allowed(self):
        require_manager(_user("manager"))  # no raise

    @pytest.mark.parametrize("role", ["member", "squad_lead", "leadership"])
    def test_other_roles_forbidden(self, role):
        with pytest.raises(HTTPException) as exc:
            require_manager(_user(role))
        assert exc.value.status_code == 403
