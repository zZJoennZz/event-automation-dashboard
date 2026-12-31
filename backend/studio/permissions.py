from rest_framework.exceptions import NotFound, PermissionDenied
from .models import Membership, Draft

EDITOR_ROLES = {Membership.Role.OWNER, Membership.Role.REVIEWER, Membership.Role.MEMBER}
DRAFT_ROLES = EDITOR_ROLES | {Membership.Role.AGENT}

def membership(user, brand, *, lock=False):
    qs = Membership.objects.filter(user=user, brand=brand)
    if lock:
        qs = qs.select_for_update()
    member = qs.first()
    if member is None:
        raise NotFound("Resource not found.")
    return member

def require_role(member, allowed):
    if member.role not in allowed:
        raise PermissionDenied("Your brand role does not permit this action.")

def require_reviewer(member, channel):
    allowed = {Membership.Role.OWNER}
    if channel != Draft.Channel.LUMA:
        allowed.add(Membership.Role.REVIEWER)
    require_role(member, allowed)
