from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication as BaseJWTAuthentication

# What an account still on its emailed one-time password may do: read its profile, change the password, sign out.
ALLOWED_BEFORE_PASSWORD_CHANGE = {
    ('auth-profile', 'GET'),
    ('auth-change-password', 'POST'),
    ('auth-logout', 'POST'),
}


class PasswordChangeRequired(PermissionDenied):
    default_detail = 'You must choose a new password before using SkillSense.'
    default_code = 'password_change_required'


class JWTAuthentication(BaseJWTAuthentication):
    """SimpleJWT authentication that holds users with a one-time password to the change-password step.

    The frontend sends them to the "choose your password" page; this enforces it for direct API calls too.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None and result[0].must_change_password:
            match = getattr(request, 'resolver_match', None)
            if (getattr(match, 'url_name', None), request.method) not in ALLOWED_BEFORE_PASSWORD_CHANGE:
                raise PasswordChangeRequired()
        return result
