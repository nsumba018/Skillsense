import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .invitations import InvitationEmailError, complete_invitation, create_invitation, resend_invitation
from .models import Institution, Invitation
from .permissions import IsAdminUser
from .serializers import (
    AdminUserSerializer,
    ChangePasswordSerializer,
    InstitutionSerializer,
    LoginSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileSerializer,
    RegisterSerializer,
    SessionSerializer,
    UserSerializer,
)
from .tokens import active_tokens, refresh_jti, revoke_tokens

User = get_user_model()
logger = logging.getLogger(__name__)


class EmailNotSent(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = 'email_not_sent'


@extend_schema(responses={403: OpenApiTypes.OBJECT})
class RegisterView(APIView):
    """POST /api/auth/register/: Disabled — invite-only system."""
    permission_classes = [AllowAny]

    def post(self, request):
        return Response(
            {'detail': 'Self-registration is disabled. Please contact an administrator.'},
            status=status.HTTP_403_FORBIDDEN,
        )


class LoginView(TokenObtainPairView):
    """POST /api/auth/login/: Get JWT access + refresh tokens."""
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer


class RefreshView(TokenRefreshView):
    """POST /api/auth/refresh/: Refresh an expired access token."""
    permission_classes = [AllowAny]


class LogoutView(generics.GenericAPIView):
    """POST /api/auth/logout/: Blacklist the refresh token."""
    serializer_class = LogoutSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.data.get('refresh')
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()
            return Response(status=status.HTTP_205_RESET_CONTENT)
        except Exception:
            return Response(status=status.HTTP_400_BAD_REQUEST)


class ProfileView(generics.RetrieveUpdateAPIView):
    """
    GET  /api/auth/me/: Get current user profile.
    PUT  /api/auth/me/: Update profile.
    """
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class InstitutionListView(generics.ListAPIView):
    """GET /api/auth/institutions/: Institutions a user can belong to (public: the sign-up form needs it)."""
    queryset = Institution.objects.all()
    serializer_class = InstitutionSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class ChangePasswordView(generics.GenericAPIView):
    """POST /api/auth/change-password/: Change the current user's password; other sessions are signed out."""
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save(update_fields=['password'])
        complete_invitation(request.user)
        revoked = revoke_tokens(request.user, except_jti=refresh_jti(serializer.validated_data.get('refresh')))
        return Response({'detail': 'Password updated.', 'other_sessions_signed_out': revoked})


class PasswordResetRequestView(generics.GenericAPIView):
    """POST /api/auth/password-reset/: Email a reset link. Always answers 200 so accounts can't be enumerated."""
    serializer_class = PasswordResetRequestSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        user = User.objects.filter(Q(email__iexact=email) | Q(contact_email__iexact=email), is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
            minutes = settings.PASSWORD_RESET_TIMEOUT // 60
            send_mail(
                'Reset your SkillSense password',
                f"Hello {user.first_name or user.email},\n\n"
                f"Use the link below to choose a new password. It expires in {minutes} minutes.\n\n{link}\n\n"
                "If you didn't request this, you can ignore this email.",
                settings.DEFAULT_FROM_EMAIL,
                [user.mail_to],
            )
        return Response({'detail': 'If an account exists for that email, a reset link has been sent.'})


class PasswordResetConfirmView(generics.GenericAPIView):
    """POST /api/auth/password-reset/confirm/: Set a new password using the emailed uid + token."""
    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        invalid = ValidationError({'detail': 'This reset link is invalid or has expired.'})
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data['uid'])), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise invalid
        if not default_token_generator.check_token(user, data['token']):
            raise invalid
        try:
            validate_password(data['new_password'], user)
        except DjangoValidationError as e:
            raise ValidationError({'new_password': list(e.messages)})
        user.set_password(data['new_password'])
        user.save(update_fields=['password'])
        complete_invitation(user)
        revoke_tokens(user)
        return Response({'detail': 'Password has been reset. You can now sign in.'})


class SessionListView(APIView):
    """GET /api/auth/sessions/: Active sign-ins (refresh tokens) of the current user.
    Send this device's refresh token in the X-Refresh-Token header to have it flagged as current."""
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=SessionSerializer(many=True))
    def get(self, request):
        current = refresh_jti(request.headers.get('X-Refresh-Token'))
        rows = [
            {'id': t.id, 'created_at': t.created_at, 'expires_at': t.expires_at, 'current': t.jti == current}
            for t in active_tokens(request.user)
        ]
        return Response(SessionSerializer(rows, many=True).data)


class SessionRevokeView(APIView):
    """DELETE /api/auth/sessions/:id/: Sign out one of the current user's sessions."""
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        token = active_tokens(request.user).filter(pk=pk).first()
        if not token:
            raise NotFound('Session not found.')
        BlacklistedToken.objects.get_or_create(token=token)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminUserListView(generics.ListCreateAPIView):
    """GET/POST /api/auth/users/: List or invite users (administrators only)."""
    queryset = User.objects.select_related('institution').all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminUser]
    filterset_fields = ['role', 'is_active', 'institution']
    search_fields = ['email', 'contact_email', 'first_name', 'last_name']
    ordering_fields = ['date_joined', 'last_login', 'email']

    def perform_create(self, serializer):
        # All or nothing: if the email can't be sent, the new account is rolled back so the admin can simply retry.
        try:
            with transaction.atomic():
                user = serializer.save()
                create_invitation(user, self.request.user)
        except InvitationEmailError as exc:
            logger.error('Invitation email to %s failed: %s', serializer.validated_data.get('contact_email'), exc)
            raise EmailNotSent(
                f"The invitation email to {serializer.validated_data.get('contact_email')} could not be sent, "
                "so no account was created. Check the email settings and try again."
            )


class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/auth/users/:id/: Change a user's role, institution or active status (administrators only)."""
    queryset = User.objects.select_related('institution').all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminUser]


@extend_schema(responses=OpenApiTypes.OBJECT)
class ResendInviteView(APIView):
    """POST /api/auth/invite/resend/: Issue a new one-time password and email it again (the old one stops working)."""
    permission_classes = [IsAdminUser]

    def post(self, request):
        user_id = request.data.get('user_id')
        if not user_id:
            raise ValidationError({'user_id': 'user_id is required.'})
        try:
            invitation = Invitation.objects.select_related('user').get(user_id=user_id)
        except Invitation.DoesNotExist:
            raise NotFound('No invitation found for this user.')
        if invitation.status == Invitation.Status.ACCEPTED or not invitation.user.must_change_password:
            raise ValidationError({'detail': 'This user has already set their password.'})
        try:
            with transaction.atomic():
                resend_invitation(invitation)
        except InvitationEmailError as exc:
            logger.error('Invitation email to %s failed: %s', invitation.user.mail_to, exc)
            raise EmailNotSent(
                f'The invitation email to {invitation.user.mail_to} could not be sent. '
                'Their previous one-time password still works. Check the email settings and try again.'
            )
        return Response({'detail': f'A new one-time password was sent to {invitation.user.mail_to}.'})
