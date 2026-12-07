
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

User = get_user_model()


# ==========================================
# SIGNUP
# ==========================================

def signup_view(request):

    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":

        name = request.POST.get("name", "").strip()
        phone = request.POST.get("phone", "").strip()
        role = request.POST.get("role", "").strip().upper()
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not name:
            messages.error(request, "Please enter your full name.")
            return redirect("signup")

        if not phone.isdigit() or len(phone) != 10:
            messages.error(request, "Enter a valid 10-digit phone number.")
            return redirect("signup")

        # Superuser registration is never allowed through public signup.
        if role not in ["CUSTOMER", "MANAGER", "STAFF"]:
            messages.error(request, "Invalid registration role.")
            return redirect("signup")

        if User.objects.filter(phone_number=phone).exists():
            messages.error(request, "Phone number is already registered.")
            return redirect("signup")

        # CUSTOMER SIGNUP
        if role == "CUSTOMER":

            customer_username = f"customer_{phone}"

            if User.objects.filter(username=customer_username).exists():
                messages.error(request, "Customer account already exists.")
                return redirect("signup")

            user = User(
                username=customer_username,
                first_name=name,
                phone_number=phone,
                role=User.Role.CUSTOMER,
                is_active=True,
                is_staff=False,
                is_superuser=False,
                approval_status=User.ApprovalStatus.NOT_REQUIRED,
            )

            # Customer login currently uses name + phone.
            user.set_unusable_password()
            user.save()

            messages.success(
                request,
                "Customer registration successful! Please login."
            )
            return redirect("login")

        # MANAGER / STAFF SIGNUP
        if not username or not password:
            messages.error(request, "Enter username and password.")
            return redirect("signup")

        if len(password) < 8:
            messages.error(
                request,
                "Password must contain at least 8 characters."
            )
            return redirect("signup")

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, "Username already exists.")
            return redirect("signup")

        User.objects.create_user(
            username=username,
            password=password,
            first_name=name,
            phone_number=phone,
            role=role,
            is_active=False,
            is_staff=False,
            is_superuser=False,
            approval_status=User.ApprovalStatus.PENDING,
        )

        messages.success(
            request,
            "Registration submitted successfully! "
            "Please wait for Superuser approval."
        )
        return redirect("login")

    return render(request, "accounts/signup.html")


# ==========================================
# LOGIN
# ==========================================

def login_view(request):

    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":

        role = request.POST.get("role", "").strip().upper()

        # CUSTOMER LOGIN: NAME + PHONE
        if role == User.Role.CUSTOMER:

            name = request.POST.get("name", "").strip()
            phone = request.POST.get("phone", "").strip()

            if not name or not phone.isdigit() or len(phone) != 10:
                messages.error(
                    request,
                    "Enter your registered name and valid 10-digit phone number."
                )
                return redirect("login")

            customer = User.objects.filter(
                first_name__iexact=name,
                phone_number=phone,
                role=User.Role.CUSTOMER,
                is_active=True,
                is_superuser=False,
            ).first()

            if customer:
                login(
                    request,
                    customer,
                    backend="django.contrib.auth.backends.ModelBackend"
                )
                return redirect("dashboard")

            messages.error(
                request,
                "Customer account not found. Check your name and phone number."
            )
            return redirect("login")

        # SUPERUSER / MANAGER / STAFF LOGIN
        if role in [
            User.Role.SUPERUSER,
            User.Role.MANAGER,
            User.Role.STAFF,
        ]:

            username = request.POST.get("username", "").strip()
            password = request.POST.get("password", "")

            if not username or not password:
                messages.error(request, "Enter username and password.")
                return redirect("login")

            # Exact username matching is intentional.
            user_record = User.objects.filter(
                username=username
            ).first()

            if not user_record:
                messages.error(request, "Invalid username or password.")
                return redirect("login")

            # Verify selected role.
            if user_record.role != role:
                messages.error(
                    request,
                    "Incorrect account type selected."
                )
                return redirect("login")

            # Verify password before revealing approval status.
            if not user_record.check_password(password):
                messages.error(request, "Invalid username or password.")
                return redirect("login")

            # SUPERUSER VALIDATION
            if role == User.Role.SUPERUSER:

                if not user_record.is_superuser:
                    messages.error(
                        request,
                        "Superuser access denied."
                    )
                    return redirect("login")

            # MANAGER / STAFF APPROVAL VALIDATION
            elif role in [User.Role.MANAGER, User.Role.STAFF]:

                if user_record.approval_status == User.ApprovalStatus.PENDING:
                    messages.warning(
                        request,
                        "Your account is waiting for Superuser approval."
                    )
                    return redirect("login")

                if user_record.approval_status == User.ApprovalStatus.REJECTED:
                    messages.error(
                        request,
                        "Your registration was rejected. Contact the Superuser."
                    )
                    return redirect("login")

                if user_record.approval_status != User.ApprovalStatus.APPROVED:
                    messages.error(
                        request,
                        "Your account has not been approved."
                    )
                    return redirect("login")

            # ACTIVE ACCOUNT VALIDATION
            if not user_record.is_active:
                messages.error(
                    request,
                    "Your account is inactive. Contact the Superuser."
                )
                return redirect("login")

            # Authenticate with Django.
            user = authenticate(
                request,
                username=user_record.username,
                password=password,
            )

            if user is None:
                messages.error(
                    request,
                    "Login failed. Please contact the Superuser if the issue continues."
                )
                return redirect("login")

            # Final Superuser verification.
            if role == User.Role.SUPERUSER:
                if not user.is_superuser or user.role != User.Role.SUPERUSER:
                    messages.error(
                        request,
                        "Unauthorized Superuser access."
                    )
                    return redirect("login")

            login(request, user)
            return redirect("dashboard")

        messages.error(request, "Please select a valid account role.")
        return redirect("login")

    return render(request, "accounts/login.html")


# ==========================================
# ROLE-BASED DASHBOARD
# ==========================================

@login_required
def dashboard(request):

    user = request.user

    context = {
        "pending_users": [],
        "all_users": [],
    }

    if user.is_superuser and user.role == User.Role.SUPERUSER:

        context["pending_users"] = User.objects.filter(
            role__in=[
                User.Role.MANAGER,
                User.Role.STAFF,
            ],
            approval_status=User.ApprovalStatus.PENDING,
            is_active=False,
        ).order_by("date_joined")

        context["all_users"] = User.objects.all().order_by(
            "-date_joined"
        )

    elif user.role == User.Role.MANAGER:
        pass

    elif user.role == User.Role.STAFF:
        pass

    elif user.role == User.Role.CUSTOMER:
        pass

    else:
        messages.error(
            request,
            "Your account role is not configured correctly."
        )

    return render(request, "accounts/dashboard.html", context)


# ==========================================
# SUPERUSER APPROVAL
# ==========================================

@login_required
@require_POST
def approval_action(request, user_id):

    # Only the actual Superuser can approve or reject accounts.
    if (
        not request.user.is_superuser
        or request.user.role != User.Role.SUPERUSER
    ):
        messages.error(
            request,
            "Only the authorized Superuser can approve registrations."
        )
        return redirect("dashboard")

    employee = get_object_or_404(
        User,
        id=user_id,
        role__in=[
            User.Role.MANAGER,
            User.Role.STAFF,
        ],
        approval_status=User.ApprovalStatus.PENDING,
        is_active=False,
        is_superuser=False,
    )

    action = request.POST.get("action", "").strip().lower()

    if action == "approve":

        employee.approval_status = User.ApprovalStatus.APPROVED
        employee.is_active = True
        employee.is_staff = False

        employee.save(
            update_fields=[
                "approval_status",
                "is_active",
                "is_staff",
            ]
        )

        messages.success(
            request,
            f"{employee.first_name} has been approved successfully."
        )

    elif action == "reject":

        employee.approval_status = User.ApprovalStatus.REJECTED
        employee.is_active = False
        employee.is_staff = False

        employee.save(
            update_fields=[
                "approval_status",
                "is_active",
                "is_staff",
            ]
        )

        messages.success(
            request,
            f"{employee.first_name}'s registration has been rejected."
        )

    else:
        messages.error(request, "Invalid approval action.")

    return redirect("dashboard")


# ==========================================
# LOGOUT
# ==========================================

@login_required
@require_POST
def logout_view(request):

    logout(request)

    messages.success(request, "Logged out successfully.")

    return redirect("login")
