from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import User
from .permissions import IsAdminRole
from .serializers import (
    LoginSerializer,
    PasswordResetSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)



class LoginView(APIView):
    """
    POST /api/auth/login/
    Authenticates user credentials and returns a secure token and user profile.
    """
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            detail = serializer.errors.get("detail", ["Invalid credentials."])
            if any("inactive" in str(msg).lower() for msg in detail):
                return Response(serializer.errors, status=status.HTTP_403_FORBIDDEN)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        user_data = UserSerializer(user).data

        return Response(
            {
                "token": token.key,
                "user": user_data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """
    POST /api/auth/logout/
    Invalidates the current authenticated user's authentication token.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        Token.objects.filter(user=request.user).delete()
        return Response(
            {"detail": "Successfully logged out."},
            status=status.HTTP_200_OK,
        )


class CurrentUserView(APIView):
    """
    GET /api/auth/me/
    Retrieves profile information for the currently authenticated user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        serializer = UserSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class UserListCreateView(generics.ListCreateAPIView):
    """
    GET /api/accounts/users/ -> List all users (Admin only)
    POST /api/accounts/users/ -> Create a new user (Admin only)
    """
    permission_classes = [IsAuthenticated, IsAdminRole]
    queryset = User.objects.all().order_by("-date_joined")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UserCreateSerializer
        return UserSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        read_serializer = UserSerializer(user)
        headers = self.get_success_headers(read_serializer.data)
        return Response(read_serializer.data, status=status.HTTP_201_CREATED, headers=headers)


class UserDetailView(generics.RetrieveUpdateAPIView):
    """
    GET /api/accounts/users/<id>/ -> Retrieve single user details (Admin only)
    PATCH /api/accounts/users/<id>/ -> Update user details and role (Admin only)
    """
    permission_classes = [IsAuthenticated, IsAdminRole]
    queryset = User.objects.all()

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UserUpdateSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        read_serializer = UserSerializer(user)
        return Response(read_serializer.data, status=status.HTTP_200_OK)


class UserResetPasswordView(APIView):
    """
    POST /api/accounts/users/<id>/reset-password/
    Administrator action to set a new password securely for an existing user.
    """
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, pk, *args, **kwargs):
        try:
            target_user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_password = serializer.validated_data["password"]
        target_user.set_password(new_password)
        target_user.save()

        # Invalidate existing auth tokens for the user
        Token.objects.filter(user=target_user).delete()

        return Response(
            {"detail": f"Password for user '{target_user.username}' has been successfully reset."},
            status=status.HTTP_200_OK,
        )


class UserDeactivateView(APIView):
    """
    POST /api/accounts/users/<id>/deactivate/
    Deactivates a user account while preserving all historical references.
    Guards against deactivating the last active administrator.
    """
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, pk, *args, **kwargs):
        try:
            target_user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not target_user.is_active:
            return Response(
                {
                    "detail": f"User '{target_user.username}' is already deactivated.",
                    "user": UserSerializer(target_user).data,
                },
                status=status.HTTP_200_OK,
            )

        # Protect last active administrator
        if target_user.role == User.Role.ADMIN:
            active_admins = User.objects.filter(
                role=User.Role.ADMIN,
                is_active=True,
            ).exclude(pk=target_user.pk).count()
            if active_admins == 0:
                return Response(
                    {"detail": "Cannot deactivate the last active administrator."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        target_user.is_active = False
        target_user.save()

        # Invalidate active authentication tokens
        Token.objects.filter(user=target_user).delete()

        return Response(
            {
                "detail": f"User '{target_user.username}' has been successfully deactivated.",
                "user": UserSerializer(target_user).data,
            },
            status=status.HTTP_200_OK,
        )


class UserReactivateView(APIView):
    """
    POST /api/accounts/users/<id>/reactivate/
    Restores active status to a previously deactivated account.
    """
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, pk, *args, **kwargs):
        try:
            target_user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        target_user.is_active = True
        target_user.save()

        return Response(
            {
                "detail": f"User '{target_user.username}' has been successfully reactivated.",
                "user": UserSerializer(target_user).data,
            },
            status=status.HTTP_200_OK,
        )

