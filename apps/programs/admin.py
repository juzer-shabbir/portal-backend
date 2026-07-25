from django.contrib import admin

from .models import Batch, Enrolment, Lesson, Module, Program


class ModuleInline(admin.TabularInline):
    model = Module
    extra = 0


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ["title", "status", "category", "created_by", "created_at"]
    list_filter = ["status", "category"]
    search_fields = ["title", "slug"]
    inlines = [ModuleInline]


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 0


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ["title", "program", "order"]
    list_filter = ["program"]
    inlines = [LessonInline]


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ["title", "module", "content_type", "order", "duration_minutes"]
    list_filter = ["content_type"]


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ["name", "program", "instructor", "start_date", "end_date", "status"]
    list_filter = ["status"]


@admin.register(Enrolment)
class EnrolmentAdmin(admin.ModelAdmin):
    list_display = ["student", "batch", "status", "enrolled_at", "completed_at"]
    list_filter = ["status"]
