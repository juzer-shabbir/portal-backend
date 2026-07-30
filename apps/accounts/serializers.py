from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User, Invitation, Role


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Extends the default JWT serializer to embed role and identity claims
    directly in the token, so the frontend doesn't need a separate /me
    round-trip just to know what the user can do.
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["email"] = user.email
        token["role"] = user.role
        token["full_name"] = user.full_name
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        try:
            from apps.audit.models import log_action

            log_action(self.user, "user.login")
        except Exception:
            # Audit logging is a nice-to-have — apps.audit only exists in
            # tenant schemas, not the public schema, so Provider Admin
            # logins (which authenticate against public) would otherwise
            # break here. A logging failure must never block a real login.
            pass
        return data


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "role", "is_active", "created_at"]
        read_only_fields = ["id", "role", "is_active", "created_at"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    invitation_token = serializers.UUIDField(write_only=True)

    class Meta:
        model = User
        fields = ["email", "password", "first_name", "last_name", "invitation_token"]

    def validate(self, attrs):
        token = attrs.get("invitation_token")
        try:
            invitation = Invitation.objects.get(token=token)
        except Invitation.DoesNotExist:
            raise serializers.ValidationError({"invitation_token": "Invalid invitation."})

        if invitation.is_accepted:
            raise serializers.ValidationError({"invitation_token": "Invitation already used."})
        if invitation.is_expired:
            raise serializers.ValidationError({"invitation_token": "Invitation has expired."})
        if invitation.email.lower() != attrs["email"].lower():
            raise serializers.ValidationError(
                {"email": "Email does not match the invitation."}
            )

        attrs["_invitation"] = invitation
        return attrs

    def create(self, validated_data):
        invitation = validated_data.pop("_invitation")
        validated_data.pop("invitation_token")
        password = validated_data.pop("password")

        user = User(**validated_data, role=invitation.role)
        user.set_password(password)
        user.save()

        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=["accepted_at"])

        return user


class InvitationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ["email", "role", "token", "expires_at"]
        read_only_fields = ["token", "expires_at"]

    def validate_role(self, value):
        request = self.context["request"]
        inviter_role = request.user.role

        if value == Role.PROVIDER_ADMIN and inviter_role != Role.PROVIDER_ADMIN:
            raise serializers.ValidationError(
                "Only a Provider Admin can invite another Provider Admin."
            )
        return value

    def create(self, validated_data):
        from datetime import timedelta

        request = self.context["request"]
        return Invitation.objects.create(
            **validated_data,
            invited_by=request.user,
            expires_at=timezone.now() + timedelta(days=7),
        )
