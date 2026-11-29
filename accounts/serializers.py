from django.contrib.auth import authenticate
from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    """
    Read-only serializer for user profile data.
    Strictly excludes passwords, password hashes, and security tokens.
    """
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "date_joined",
        ]
        read_only_fields = fields


class UserCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating new user accounts by an administrator.
    Securely hashes password and ensures role validity.
    """
    password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=6,
        style={"input_type": "password"},
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    first_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=150)
    role = serializers.ChoiceField(choices=User.Role.choices, default=User.Role.AUDITOR)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "password",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "is_active", "date_joined"]

    def validate_username(self, value):
        trimmed = value.strip()
        if not trimmed:
            raise serializers.ValidationError("Username cannot be empty.")
        if User.objects.filter(username__iexact=trimmed).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return trimmed

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            role=validated_data.get("role", User.Role.AUDITOR),
            is_active=True,
        )
        user.set_password(password)
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for updating existing user profiles by an administrator.
    Guards against deactivating or demoting the last active administrator.
    """
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "username", "date_joined"]

    def validate(self, attrs):
        user = self.instance
        if user:
            target_role = attrs.get("role", user.role)
            target_active = attrs.get("is_active", user.is_active)

            was_active_admin = (user.role == User.Role.ADMIN and user.is_active)
            will_be_active_admin = (target_role == User.Role.ADMIN and target_active)

            if was_active_admin and not will_be_active_admin:
                other_active_admins = User.objects.filter(
                    role=User.Role.ADMIN,
                    is_active=True,
                ).exclude(pk=user.pk).count()
                if other_active_admins == 0:
                    raise serializers.ValidationError(
                        {"detail": "Cannot deactivate or change the role of the last active administrator."}
                    )
        return attrs


class PasswordResetSerializer(serializers.Serializer):
    """
    Serializer for administrator-initiated password resets.
    """
    password = serializers.CharField(
        write_only=True,
        required=True,
        min_length=6,
        style={"input_type": "password"},
    )



class LoginSerializer(serializers.Serializer):
    """
    Validates user credentials for authentication.
    """
    username = serializers.CharField(
        required=True,
        write_only=True,
        trim_whitespace=True,
    )
    password = serializers.CharField(
        required=True,
        write_only=True,
        style={"input_type": "password"},
        trim_whitespace=False,
    )

    def validate(self, attrs):
        username = attrs.get("username")
        password = attrs.get("password")

        if not username or not password:
            raise serializers.ValidationError(
                {"detail": "Both username and password are required."}
            )

        user = authenticate(
            request=self.context.get("request"),
            username=username,
            password=password,
        )

        if user is None:
            # Check if valid credentials belong to an inactive user
            try:
                potential_user = User.objects.get_by_natural_key(username)
                if potential_user.check_password(password) and not potential_user.is_active:
                    raise serializers.ValidationError(
                        {"detail": "This account is inactive. Please contact an administrator."}
                    )
            except User.DoesNotExist:
                pass

            raise serializers.ValidationError(
                {"detail": "Invalid username or password."}
            )

        attrs["user"] = user
        return attrs
