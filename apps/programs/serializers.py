from rest_framework import serializers

from apps.accounts.models import Role

from .models import Batch, Enrolment, Lesson, Module, Program


class LessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = [
            "id", "module", "title", "content_type",
            "content_url", "content_text", "order", "duration_minutes",
        ]


class ModuleSerializer(serializers.ModelSerializer):
    lessons = LessonSerializer(many=True, read_only=True)

    class Meta:
        model = Module
        fields = ["id", "program", "title", "description", "order", "lessons"]


class ProgramSerializer(serializers.ModelSerializer):
    modules = ModuleSerializer(many=True, read_only=True)

    class Meta:
        model = Program
        fields = [
            "id", "title", "slug", "description", "category", "status",
            "prerequisites", "created_by", "created_at", "updated_at", "modules",
        ]
        read_only_fields = ["created_by", "created_at", "updated_at"]

    def validate_prerequisites(self, value):
        instance = self.instance
        if instance and instance in value:
            raise serializers.ValidationError("A program cannot be a prerequisite of itself.")
        return value

    def create(self, validated_data):
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class ProgramSummarySerializer(serializers.ModelSerializer):
    """Lightweight representation used when nesting a Program inside Batch output."""

    class Meta:
        model = Program
        fields = ["id", "title", "slug", "status"]


class BatchSerializer(serializers.ModelSerializer):
    program_detail = ProgramSummarySerializer(source="program", read_only=True)
    seats_taken = serializers.ReadOnlyField()
    is_full = serializers.ReadOnlyField()

    class Meta:
        model = Batch
        fields = [
            "id", "program", "program_detail", "name", "instructor",
            "start_date", "end_date", "capacity", "status",
            "seats_taken", "is_full", "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date must be after start date."})
        return attrs


class EnrolmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Enrolment
        fields = ["id", "batch", "student", "status", "enrolled_at", "completed_at"]
        read_only_fields = ["enrolled_at", "completed_at"]
        extra_kwargs = {"student": {"required": False}}
        validators = []

    def validate(self, attrs):
        request = self.context.get("request")
        if "student" not in attrs and request and request.user.role == Role.STUDENT:
            attrs["student"] = request.user

        batch = attrs.get("batch", getattr(self.instance, "batch", None))
        student = attrs.get("student", getattr(self.instance, "student", None))

        if self.instance is None:
            if batch.program.status != "published":
                raise serializers.ValidationError(
                    "This program isn't open for enrolment yet."
                )
            # A previously dropped or rejected request shouldn't block a
            # fresh one — only an active/pending/completed record counts
            # as "already has a relationship with this batch".
            existing = Enrolment.objects.filter(batch=batch, student=student).exclude(
                status__in=["dropped", "rejected"]
            )
            if existing.exists():
                raise serializers.ValidationError(
                    "This student already has an active enrolment or pending request for this batch."
                )
            if batch.is_full:
                raise serializers.ValidationError("This batch is full.")

            unmet = batch.program.prerequisites.exclude(
                id__in=Enrolment.objects.filter(
                    student=student, status="completed"
                ).values_list("batch__program_id", flat=True)
            )
            if unmet.exists():
                titles = ", ".join(unmet.values_list("title", flat=True))
                raise serializers.ValidationError(
                    f"Student has not completed required prerequisite(s): {titles}"
                )

        return attrs
