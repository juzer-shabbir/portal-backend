from django.utils import timezone
from rest_framework import serializers

from .models import (
    Assignment,
    AssignmentSubmission,
    Choice,
    LessonProgress,
    Question,
    Quiz,
    QuizAnswer,
    QuizAttempt,
)


class LessonProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = LessonProgress
        fields = ["id", "enrolment", "lesson", "status", "started_at", "completed_at"]
        read_only_fields = ["status", "started_at", "completed_at"]


# ---------------------------------------------------------------------------
# Quizzes
# ---------------------------------------------------------------------------

class ChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ["id", "text", "is_correct"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        # Hide the correct answer from students taking the quiz.
        if request and not self.context.get("reveal_answers", False):
            from apps.accounts.models import Role

            if getattr(request.user, "role", None) == Role.STUDENT:
                data.pop("is_correct", None)
        return data


class QuestionSerializer(serializers.ModelSerializer):
    choices = ChoiceSerializer(many=True)

    class Meta:
        model = Question
        fields = ["id", "quiz", "text", "question_type", "order", "points", "choices"]

    def create(self, validated_data):
        choices_data = validated_data.pop("choices")
        question = Question.objects.create(**validated_data)
        for choice_data in choices_data:
            Choice.objects.create(question=question, **choice_data)
        return question


class QuizSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = [
            "id", "lesson", "title", "description",
            "pass_percentage", "time_limit_minutes", "max_attempts", "questions",
        ]


class QuizAnswerInputSerializer(serializers.Serializer):
    """Input shape for submitting answers: one entry per question."""

    question = serializers.PrimaryKeyRelatedField(queryset=Question.objects.all())
    selected_choices = serializers.PrimaryKeyRelatedField(
        queryset=Choice.objects.all(), many=True
    )


class QuizAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizAttempt
        fields = [
            "id", "quiz", "student", "attempt_number",
            "started_at", "submitted_at", "score", "passed",
        ]
        read_only_fields = [
            "student", "attempt_number", "started_at", "submitted_at", "score", "passed",
        ]

    def validate_quiz(self, quiz):
        request = self.context["request"]
        if self.instance is None:
            existing_attempts = QuizAttempt.objects.filter(
                quiz=quiz, student=request.user
            ).count()
            if quiz.max_attempts and existing_attempts >= quiz.max_attempts:
                raise serializers.ValidationError(
                    f"Maximum attempts ({quiz.max_attempts}) reached for this quiz."
                )
        return quiz

    def create(self, validated_data):
        request = self.context["request"]
        attempt_number = (
            QuizAttempt.objects.filter(
                quiz=validated_data["quiz"], student=request.user
            ).count()
            + 1
        )
        return QuizAttempt.objects.create(
            **validated_data, student=request.user, attempt_number=attempt_number
        )


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------

class AssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        fields = ["id", "lesson", "title", "instructions", "max_score", "due_at"]


class AssignmentSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentSubmission
        fields = [
            "id", "assignment", "student", "submission_text", "submission_file_url",
            "status", "submitted_at", "grade", "feedback", "graded_by", "graded_at",
        ]
        read_only_fields = [
            "student", "status", "submitted_at", "grade", "feedback", "graded_by", "graded_at",
        ]

    def create(self, validated_data):
        validated_data["student"] = self.context["request"].user
        return super().create(validated_data)


class GradeSubmissionSerializer(serializers.Serializer):
    """Used by the staff-only 'grade' action on AssignmentSubmissionViewSet."""

    grade = serializers.IntegerField(min_value=0)
    feedback = serializers.CharField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=["graded", "returned"])

    def save(self, **kwargs):
        submission = self.context["submission"]
        grader = self.context["request"].user
        submission.grade = self.validated_data["grade"]
        submission.feedback = self.validated_data.get("feedback", "")
        submission.status = self.validated_data["status"]
        submission.graded_by = grader
        submission.graded_at = timezone.now()
        submission.save(
            update_fields=["grade", "feedback", "status", "graded_by", "graded_at"]
        )
        return submission
