
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models


class User(AbstractUser):

    class Role(models.TextChoices):
        SUPERUSER = "SUPERUSER", "Superuser"
        CUSTOMER = "CUSTOMER", "Customer"
        STAFF = "STAFF", "Kitchen Staff"
        MANAGER = "MANAGER", "Manager"

    class ApprovalStatus(models.TextChoices):
        NOT_REQUIRED = "NOT_REQUIRED", "Not Required"
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER
    )

    phone_number = models.CharField(
        max_length=10,
        unique=True,
        null=True,
        blank=True,
        validators=[
            RegexValidator(
                regex=r"^[0-9]{10}$",
                message="Phone number must contain exactly 10 digits."
            )
        ]
    )

    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.NOT_REQUIRED
    )

    def save(self, *args, **kwargs):

        # Django superuser account
        if self.is_superuser:
            self.role = self.Role.SUPERUSER
            self.approval_status = self.ApprovalStatus.NOT_REQUIRED

        # Normal users cannot become superusers through role selection
        elif self.role == self.Role.SUPERUSER:
            raise ValidationError(
                "Only an authorized Django superuser can have the Superuser role."
            )

        # Staff and Manager accounts require approval
        elif self.role in [self.Role.STAFF, self.Role.MANAGER]:

            if self.approval_status == self.ApprovalStatus.NOT_REQUIRED:
                self.approval_status = self.ApprovalStatus.PENDING

            if self.approval_status == self.ApprovalStatus.APPROVED:
                self.is_active = True
            else:
                self.is_active = False

        # Customer accounts do not require approval
        elif self.role == self.Role.CUSTOMER:
            self.approval_status = self.ApprovalStatus.NOT_REQUIRED

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.username} - {self.role}"
