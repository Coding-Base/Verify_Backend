# core/serializers.py
from rest_framework import serializers
from .models import User, TechnicianProfile, Product, Rating, Report, Project, ProjectImage

class RatingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rating
        fields = ('id', 'technician', 'reviewer_name', 'reviewer_email', 'rating', 'comment', 'created_at')
        read_only_fields = ('created_at',)

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be 1-5")
        return value


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'is_technician')


class ProjectImageSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(use_url=True)
    class Meta:
        model = ProjectImage
        fields = ('id', 'image', 'caption', 'created_at')


class ProjectSerializer(serializers.ModelSerializer):
    images = ProjectImageSerializer(many=True, read_only=True)
    owner = serializers.PrimaryKeyRelatedField(read_only=True)
    public_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Project
        fields = ('id', 'owner', 'title', 'description', 'exact_location',
                  'client_name', 'client_contact', 'images', 'public_id', 'created_at')
        read_only_fields = ('owner', 'public_id', 'created_at')


class TechnicianProfileSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    average_rating = serializers.SerializerMethodField(read_only=True)
    rating_count = serializers.SerializerMethodField(read_only=True)
    profile_image = serializers.ImageField(use_url=True, allow_null=True, required=False)
    nin_image = serializers.ImageField(use_url=True, allow_null=True, required=False)

    is_verified = serializers.BooleanField(read_only=True)
    nin_verified_at = serializers.DateTimeField(read_only=True, allow_null=True)

    class Meta:
        model = TechnicianProfile
        fields = [
            'id', 'user', 'full_name', 'date_of_birth', 'exact_location',
            'phone_number', 'nin', 'profile_image', 'nin_image',
            'service', 'experience_years', 'bio', 'public_id', 'created_at',
            'average_rating', 'rating_count', 'is_verified', 'nin_verified_at'
        ]
        read_only_fields = ['public_id', 'created_at', 'average_rating', 'rating_count', 'is_verified', 'nin_verified_at']

    def get_average_rating(self, obj):
        val = obj.avg_rating
        return float(val) if val is not None else None

    def get_rating_count(self, obj):
        return int(obj.rating_count or 0)


class ProductSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(use_url=True, required=False, allow_null=True)

    class Meta:
        model = Product
        fields = ['id', 'owner', 'title', 'description', 'price', 'image', 'created_at']
        read_only_fields = ['owner', 'created_at']


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ('id', 'reporter_email', 'target', 'reason', 'created_at')
        read_only_fields = ('created_at',)