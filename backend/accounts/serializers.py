from typing import Optional

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import Institution, Invitation

User = get_user_model()


class InstitutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Institution
        fields = ['id', 'name', 'type', 'description', 'created_at']
        read_only_fields = ['id', 'created_at']


class UserSerializer(serializers.ModelSerializer):
    institution = InstitutionSerializer(read_only=True)
    institution_id = serializers.PrimaryKeyRelatedField(
        queryset=Institution.objects.all(),
        source='institution',
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = [
            'id', 'email', 'contact_email', 'username', 'first_name', 'last_name',
            'role', 'institution', 'institution_id',
            'is_active', 'must_change_password', 'date_joined',
        ]
        read_only_fields = ['id', 'is_active', 'must_change_password', 'date_joined']


class ProfileSerializer(UserSerializer):
    """Self-service profile update: users cannot change their own role."""

    class Meta(UserSerializer.Meta):
        read_only_fields = ['id', 'role', 'is_active', 'must_change_password', 'date_joined']


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    institution_id = serializers.PrimaryKeyRelatedField(
        queryset=Institution.objects.all(),
        source='institution',
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = [
            'email', 'username', 'first_name', 'last_name',
            'password', 'password_confirm', 'role', 'institution_id',
        ]

    def validate_role(self, value):
        if value == User.UserRole.ADMIN:
            raise serializers.ValidationError("Admin accounts cannot be self-registered.")
        return value

    def validate(self, attrs):
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        # Run Django's full password validation (common, numeric, similarity, length)
        validate_password(attrs['password'])
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class LoginSerializer(TokenObtainPairSerializer):
    """Email + password sign-in. The email is matched case-insensitively; an expired one-time password is refused."""

    def validate(self, attrs):
        attrs[self.username_field] = attrs[self.username_field].strip().lower()
        data = super().validate(attrs)
        from .invitations import one_time_password_expired
        if one_time_password_expired(self.user):
            raise PermissionDenied(
                'Your one-time password has expired. Ask your administrator to resend your invitation.'
            )
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    refresh = serializers.CharField(
        write_only=True, required=False,
        help_text="This device's refresh token: it stays signed in while all other sessions are revoked.",
    )

    def validate_new_password(self, value):
        validate_password(value, self.context['request'].user)
        return value

    def validate(self, attrs):
        if not self.context['request'].user.check_password(attrs['old_password']):
            raise serializers.ValidationError({'old_password': 'Current password is incorrect.'})
        if attrs['new_password'] == attrs['old_password']:
            raise serializers.ValidationError({'new_password': 'Choose a password different from your current one.'})
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)


class SessionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    current = serializers.BooleanField()


class AdminUserSerializer(serializers.ModelSerializer):
    """User management by administrators.

    Creating a user is an invitation: the administrator gives the person's real email (contact_email); SkillSense
    generates the sign-in address (email) and a one-time password, and emails both (see accounts/invitations.py).
    """
    institution = InstitutionSerializer(read_only=True)
    institution_id = serializers.PrimaryKeyRelatedField(
        queryset=Institution.objects.all(), source='institution',
        write_only=True, required=False, allow_null=True,
    )
    invitation_status = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'contact_email', 'username', 'first_name', 'last_name', 'role',
            'institution', 'institution_id', 'is_active', 'must_change_password', 'date_joined', 'last_login',
            'invitation_status',
        ]
        read_only_fields = ['id', 'email', 'username', 'must_change_password', 'date_joined', 'last_login', 'invitation_status']
        extra_kwargs = {
            'first_name': {'required': True, 'allow_blank': False},
            'contact_email': {'required': True, 'allow_blank': False},
        }

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_invitation_status(self, obj) -> Optional[str]:
        try:
            inv = obj.invitation
        except Invitation.DoesNotExist:
            return None
        if inv.is_expired:
            return 'expired'
        return inv.status

    def validate_first_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('First name is required.')
        return value

    def validate_contact_email(self, value):
        value = value.strip().lower()
        if value.endswith('@' + settings.SKILLSENSE_LOGIN_DOMAIN.lower()):
            raise serializers.ValidationError(
                "Enter the person's own email address (where the invitation should arrive), not a SkillSense one."
            )
        others = User.objects.exclude(pk=self.instance.pk) if self.instance else User.objects.all()
        if others.filter(contact_email__iexact=value).exists() or others.filter(email__iexact=value).exists():
            raise serializers.ValidationError('Someone already has an account with this email address.')
        return value

    def create(self, validated_data):
        from .invitations import generate_login_email
        login = generate_login_email(validated_data.get('first_name', ''), validated_data.get('last_name', ''))
        user = User(email=login, username=login, **validated_data)
        user.set_unusable_password()  # replaced by the one-time password when the invitation is created
        user.save()
        return user

    def update(self, instance, validated_data):
        request = self.context.get('request')
        if request and instance.pk == request.user.pk:
            if validated_data.get('role', instance.role) != instance.role and instance.role == User.UserRole.ADMIN:
                raise serializers.ValidationError({'role': "You can't remove your own administrator role."})
            if validated_data.get('is_active', True) is False:
                raise serializers.ValidationError({'is_active': "You can't deactivate your own account."})
        return super().update(instance, validated_data)
