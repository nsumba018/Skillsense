"""Invite-only onboarding.

The administrator enters the person's real email address. SkillSense then:
  1. generates a sign-in address on its own domain (first.last@skillsense.rw),
  2. generates a one-time password,
  3. emails both to the real address.
On first sign-in the user must replace the one-time password with their own (see accounts/authentication.py).
"""
import re
import secrets
import unicodedata
from datetime import timedelta
from html import escape

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import Q
from django.utils import timezone

from .models import Invitation, User

ROLE_LABELS = dict(User.UserRole.choices)

# No look-alike characters (0/O, 1/l/I), so the password is easy to copy from an email.
_PASSWORD_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'


class InvitationEmailError(Exception):
    """The invitation email could not be handed to the mail service."""


def _ascii_slug(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '', text.lower())


def generate_login_email(first_name, last_name):
    """first.last@<domain>, with a number added (first.last2@...) when the address is taken."""
    local = '.'.join(p for p in (_ascii_slug(first_name), _ascii_slug(last_name)) if p) or 'user'
    domain = settings.SKILLSENSE_LOGIN_DOMAIN
    candidate, n = f'{local}@{domain}', 2
    while User.objects.filter(Q(email__iexact=candidate) | Q(username__iexact=candidate)).exists():
        candidate, n = f'{local}{n}@{domain}', n + 1
    return candidate


def generate_one_time_password(length=12):
    while True:
        pw = ''.join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(length))
        if any(c.isupper() for c in pw) and any(c.islower() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def _send_invite_email(user, password, expires_at):
    role_label = ROLE_LABELS.get(user.role, user.role)
    signin_url = f"{settings.FRONTEND_URL.rstrip('/')}/signin"
    hours = settings.INVITE_PASSWORD_VALID_HOURS
    expires_text = timezone.localtime(expires_at).strftime('%d %B %Y at %H:%M')
    name = user.first_name or 'there'
    org = f' at {user.institution.name}' if user.institution_id else ''

    text = (
        f"Hello {name},\n\n"
        f"You've been invited to SkillSense as a {role_label}{org}.\n\n"
        f"Your SkillSense sign-in details:\n"
        f"  Sign-in email:      {user.email}\n"
        f"  One-time password:  {password}\n\n"
        f"Sign in here: {signin_url}\n\n"
        f"The one-time password works for {hours} hours (until {expires_text}). "
        f"When you first sign in, you will be asked to choose your own password.\n\n"
        f"If you didn't expect this invitation, you can ignore this email.\n\n"
        f"SkillSense: Workforce Intelligence for Rwanda"
    )
    e = escape
    html = f"""\
<div style="font-family:Arial,Helvetica,sans-serif;max-width:520px;margin:0 auto;color:#1f2937">
  <div style="background:#12277B;color:#fff;padding:20px 24px;border-radius:12px 12px 0 0">
    <div style="font-size:20px;font-weight:bold">SkillSense</div>
    <div style="font-size:13px;opacity:.75">Workforce Intelligence for Rwanda</div>
  </div>
  <div style="border:1px solid #e5e7eb;border-top:0;padding:24px;border-radius:0 0 12px 12px">
    <p>Hello {e(name)},</p>
    <p>You've been invited to SkillSense as a <strong>{e(role_label)}</strong>{e(org)}.</p>
    <table style="width:100%;background:#f3f4f6;border-radius:8px;padding:12px;font-size:14px" cellpadding="6">
      <tr><td style="color:#6b7280">Sign-in email</td><td><strong>{e(user.email)}</strong></td></tr>
      <tr><td style="color:#6b7280">One-time password</td>
          <td><strong style="font-family:Consolas,monospace;font-size:16px;letter-spacing:1px">{e(password)}</strong></td></tr>
    </table>
    <p style="text-align:center;margin:24px 0">
      <a href="{e(signin_url)}" style="background:#12277B;color:#fff;text-decoration:none;padding:12px 28px;border-radius:8px;font-weight:bold">Sign in to SkillSense</a>
    </p>
    <p style="font-size:13px;color:#6b7280">The one-time password works for {hours} hours (until {e(expires_text)}).
      When you first sign in, you will be asked to choose your own password.</p>
    <p style="font-size:12px;color:#9ca3af">If you didn't expect this invitation, you can ignore this email.</p>
  </div>
</div>"""
    msg = EmailMultiAlternatives(
        "Your SkillSense account is ready", text, settings.DEFAULT_FROM_EMAIL, [user.mail_to],
    )
    msg.attach_alternative(html, 'text/html')
    try:
        msg.send()
    except Exception as exc:  # SMTP, Brevo API, timeout: all mean the person got nothing
        raise InvitationEmailError(str(exc)) from exc


def _issue_one_time_password(user):
    """Give the user a fresh one-time password; returns (password, expires_at)."""
    password = generate_one_time_password()
    user.set_password(password)
    user.must_change_password = True
    user.is_active = True
    user.save(update_fields=['password', 'must_change_password', 'is_active'])
    return password, timezone.now() + timedelta(hours=settings.INVITE_PASSWORD_VALID_HOURS)


def create_invitation(user, invited_by):
    """Run inside a transaction: if the email fails, the caller rolls the new account back."""
    password, expires_at = _issue_one_time_password(user)
    invitation = Invitation.objects.create(
        user=user,
        token=secrets.token_urlsafe(48),
        status=Invitation.Status.PENDING,
        expires_at=expires_at,
        invited_by=invited_by,
    )
    _send_invite_email(user, password, expires_at)
    return invitation


def resend_invitation(invitation):
    """New one-time password (the old one stops working) and a new email. Run inside a transaction."""
    password, expires_at = _issue_one_time_password(invitation.user)
    invitation.token = secrets.token_urlsafe(48)
    invitation.expires_at = expires_at
    invitation.status = Invitation.Status.PENDING
    invitation.save(update_fields=['token', 'expires_at', 'status', 'updated_at'])
    _send_invite_email(invitation.user, password, expires_at)
    return invitation


def complete_invitation(user):
    """The user replaced their one-time password: the invitation is done."""
    if user.must_change_password:
        user.must_change_password = False
        user.save(update_fields=['must_change_password'])
    Invitation.objects.filter(user=user, status=Invitation.Status.PENDING).update(
        status=Invitation.Status.ACCEPTED, updated_at=timezone.now(),
    )


def one_time_password_expired(user):
    if not user.must_change_password:
        return False
    inv = Invitation.objects.filter(user=user).only('expires_at').first()
    return inv is not None and inv.expires_at < timezone.now()
