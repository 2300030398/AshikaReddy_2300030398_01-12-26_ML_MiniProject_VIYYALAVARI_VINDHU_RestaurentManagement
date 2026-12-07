
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db.models import Q
from .models import StaffManagerMessage

User = get_user_model()


@login_required
def staff_manager_chat(request):
    role = request.user.role

    if role not in ["STAFF", "MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized to use this chat.")
        return redirect("dashboard")

    if role == "STAFF":
        contacts = User.objects.filter(
            role="MANAGER", is_active=True
        ).order_by("username")

    elif role == "MANAGER":
        contacts = User.objects.filter(
            role="STAFF", is_active=True
        ).order_by("username")

    else:
        contacts = User.objects.filter(
            role__in=["STAFF", "MANAGER"], is_active=True
        ).exclude(id=request.user.id).order_by("username")

    selected_contact = None
    chat_messages = []

    if request.method == "POST":
        recipient_id = request.POST.get("recipient")
        message_text = request.POST.get("message", "").strip()

        selected_contact = get_object_or_404(
            contacts, id=recipient_id
        )

        if not message_text:
            messages.error(request, "Please enter a message.")
        else:
            StaffManagerMessage.objects.create(
                sender=request.user,
                recipient=selected_contact,
                message=message_text
            )
            messages.success(request, "Message sent successfully.")

        return redirect(
            f"/menu/staff-manager-chat/?contact={selected_contact.id}"
        )

    contact_id = request.GET.get("contact")

    if contact_id:
        selected_contact = contacts.filter(id=contact_id).first()

    if not selected_contact:
        selected_contact = contacts.first()

    if selected_contact:
        chat_messages = StaffManagerMessage.objects.filter(
            Q(sender=request.user, recipient=selected_contact) |
            Q(sender=selected_contact, recipient=request.user)
        ).select_related("sender", "recipient").order_by("created_at")

        StaffManagerMessage.objects.filter(
            sender=selected_contact,
            recipient=request.user,
            is_read=False
        ).update(is_read=True)

    return render(request, "menu/staff_manager_chat.html", {
        "contacts": contacts,
        "selected_contact": selected_contact,
        "chat_messages": chat_messages,
    })
