"""Serializer DRF modul Preservation Grimoire & Smell Test untuk aplikasi Flutter."""
from rest_framework import serializers

from preservation_grimoire.models import PreservationGuide


class PreservationGuideSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source='get_category_display', read_only=True)
    author = serializers.CharField(source='author.username', read_only=True)
    total_upvotes = serializers.IntegerField(source='upvotes.count', read_only=True)
    is_upvoted = serializers.SerializerMethodField()

    class Meta:
        model = PreservationGuide
        fields = [
            'id',
            'title',
            'category',
            'category_label',
            'preservation_method',
            'content',
            'smell_indicator',
            'texture_indicator',
            'visual_indicator',
            'author',
            'total_upvotes',
            'is_upvoted',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'author', 'created_at', 'updated_at']

    def get_is_upvoted(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return obj.upvotes.filter(pk=request.user.pk).exists()
        return False