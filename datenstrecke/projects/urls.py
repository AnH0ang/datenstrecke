from django.urls import path

from datenstrecke.projects import apis

urlpatterns = [
    path("projects", apis.ProjectListApi.as_view()),
    path("projects/create", apis.ProjectCreateApi.as_view()),
    path("projects/<slug:project>", apis.ProjectGetApi.as_view()),
    path("projects/<slug:project>/health", apis.HealthGetApi.as_view()),
    path("projects/<slug:project>/update", apis.ProjectUpdateApi.as_view()),
    path("projects/<slug:project>/sync", apis.ProjectSyncApi.as_view()),
    path("projects/<slug:project>/delete", apis.ProjectDeleteApi.as_view()),
    path("projects/<slug:project>/branches", apis.BranchListApi.as_view()),
    path("projects/<slug:project>/branches/create", apis.BranchCreateApi.as_view()),
    path("projects/<slug:project>/branches/update", apis.BranchUpdateApi.as_view()),
    path("projects/<slug:project>/branches/delete", apis.BranchDeleteApi.as_view()),
    path("projects/<slug:project>/files", apis.FileListApi.as_view()),
    path("projects/<slug:project>/files/merge", apis.FileMergeApi.as_view()),
    path("projects/<slug:project>/files/<path:path>", apis.FileGetApi.as_view()),
    path("projects/<slug:project>/flow-files", apis.FlowFileListApi.as_view()),
    path("projects/<slug:project>/history", apis.CommitListApi.as_view()),
    path("projects/<slug:project>/commits", apis.CommitCreateApi.as_view()),
    path("projects/<slug:project>/commits/revert", apis.CommitRevertApi.as_view()),
    path("projects/<slug:project>/change", apis.ChangeGetApi.as_view()),
    path("projects/<slug:project>/merge-request", apis.MergeRequestSetApi.as_view()),
    path("projects/<slug:project>/uploads", apis.UploadListApi.as_view()),
    path("projects/<slug:project>/uploads/create", apis.UploadCreateApi.as_view()),
    path("projects/<slug:project>/uploads/delete", apis.UploadDeleteApi.as_view()),
]
