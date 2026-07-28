from django.utils import timezone
from rest_framework import serializers

from .models import (
    Assignment,
    AssignmentSubmission,
    Choice,
    LessonProgress,
    Question,
    QuestionType,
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
    choices = ChoiceSerializer(many=True, required=False, default=list)

    class Meta:
        model = Question
        fields = [
            "id", "quiz", "text", "question_type", "order", "points",
            "expected_answer", "choices",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        # A text-answer question's expected_answer IS the answer key —
        # never show it to students, same principle as hiding is_correct.
        if request and not self.context.get("reveal_answers", False):
            from apps.accounts.models import Role

            if getattr(request.user, "role", None) == Role.STUDENT:
                data.pop("expected_answer", None)
        return data

    def validate(self, attrs):
        question_type = attrs.get("question_type", getattr(self.instance, "question_type", None))
        choices = attrs.get("choices", [])

        if question_type == QuestionType.TEXT_ANSWER:
            return attrs  # choices not required/used for free-text questions

        if not choices or len(choices) < 2:
            raise serializers.ValidationError(
                {"choices": "Choice-based questions need at least 2 choices."}
            )

        correct_count = sum(1 for c in choices if c.get("is_correct"))
        if correct_count == 0:
            raise serializers.ValidationError(
                {"choices": "Mark at least one choice as correct."}
            )
        if question_type in (QuestionType.SINGLE_CHOICE, QuestionType.TRUE_FALSE) and correct_count > 1:
            raise serializers.ValidationError(
                {"choices": "Single choice / true-false questions can only have one correct answer."}
            )

        return attrs

    def create(self, validated_data):
        choices_data = validated_data.pop("choices", [])
        question = Question.objects.create(**validated_data)
        for choice_data in choices_data:
            Choice.objects.create(question=question, **choice_data)
        return question


class QuizSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = [
            "id", "lesson", "title", "description", "is_active",
            "pass_percentage", "time_limit_minutes", "max_attempts", "questions",
        ]

    def validate_pass_percentage(self, value):
        if not (0 <= value <= 100):
            raise serializers.ValidationError("Must be between 0 and 100.")
        return value


class QuizAnswerInputSerializer(serializers.Serializer):
    """Input shape for submitting answers: one entry per question."""

    question = serializers.PrimaryKeyRelatedField(queryset=Question.objects.all())
    selected_choices = serializers.PrimaryKeyRelatedField(
        queryset=Choice.objects.all(), many=True, required=False, default=list
    )
    text_answer = serializers.CharField(required=False, allow_blank=True, default="")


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
            if not quiz.is_active:
                raise serializers.ValidationError("This quiz isn't currently available.")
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
        fields = ["id", "lesson", "title", "instructions", "max_score", "due_at", "is_active"]

    def validate_max_score(self, value):
        if value < 1:
            raise serializers.ValidationError("Must be at least 1.")
        return value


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

    def validate(self, attrs):
        text = attrs.get("submission_text", "").strip()
        file_url = attrs.get("submission_file_url", "").strip()
        if self.instance is None and not text and not file_url:
            raise serializers.ValidationError(
                "Submit either some text or attach a file (or both)."
            )
        return attrs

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
