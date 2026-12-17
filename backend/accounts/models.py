from django.contrib.auth.models import AbstractUser
from django.db import models
from core.models import TimestampedModel


class Institution(TimestampedModel):
    """An organization that users belong to."""

    class InstitutionType(models.TextChoices):
        GOVERNMENT = 'government', 'Government'
        UNIVERSITY = 'university', 'University'
        NGO = 'ngo', 'NGO'
        PRIVATE = 'private', 'Private'
        OTHER = 'other', 'Other'

    name = models.CharField(max_length=255, unique=True)
    type = models.CharField(max_length=20, choices=InstitutionType.choices)
    description = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class User(AbstractUser):
    """Custom user model with role-based access and institution scope."""

    class UserRole(models.TextChoices):
        ADMIN = 'admin', 'Administrator'
        CAREER_TRAINING_ADVISOR = 'career_training_advisor', 'Career & Training Advisor'
        EDUCATION_CURRICULUM_PLANNER = 'education_curriculum_planner', 'Education / Curriculum Planner'
        LABOR_MARKET_ANALYST = 'labor_market_analyst', 'Labour Market Analyst'

    # The SkillSense sign-in address (e.g. jean.mugabo@skillsense.rw). It is a login name, not a mailbox.
    email = models.EmailField(unique=True)
    # The person's real address: invitations and password-reset links are sent here.
    contact_email = models.EmailField(blank=True, default='')
    # Set while the account still uses the emailed one-time password; cleared once the user picks their own.
    must_change_password = models.BooleanField(default=False)
    role = models.CharField(
        max_length=32,
        choices=UserRole.choices,
        default=UserRole.LABOR_MARKET_ANALYST,
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='users',
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    class Meta:
        ordering = ['-date_joined']

    def __str__(self):
        return f"{self.get_full_name()} ({self.role})"

    @property
    def mail_to(self):
        """Where emails for this user go: their real address when we have one, else the login address."""
        return self.contact_email or self.email

    @property
    def is_admin_user(self):
        return self.role == self.UserRole.ADMIN or self.is_superuser


class Invitation(TimestampedModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        EXPIRED = 'expired', 'Expired'

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='invitation')
    token = models.CharField(max_length=128, unique=True, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    invited_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='invitations_sent')

    def __str__(self):
        return f"Invitation for {self.user.email} ({self.status})"

    @property
    def is_expired(self):
        from django.utils import timezone
        return self.status == self.Status.PENDING and self.expires_at < timezone.now()

    