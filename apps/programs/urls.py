from rest_framework.routers import DefaultRouter

from .views import BatchViewSet, EnrolmentViewSet, LessonViewSet, ModuleViewSet, ProgramViewSet

router = DefaultRouter()
router.register("programs", ProgramViewSet, basename="program")
router.register("modules", ModuleViewSet, basename="module")
router.register("lessons", LessonViewSet, basename="lesson")
router.register("batches", BatchViewSet, basename="batch")
router.register("enrolments", EnrolmentViewSet, basename="enrolment")

urlpatterns = router.urls
