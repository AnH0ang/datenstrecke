from django.urls import path

from datenstrecke.projects.apis.branches import BranchCreateApi, BranchDeleteApi, BranchListApi, BranchUpdateApi
from datenstrecke.projects.apis.changes import ChangeGetApi, MergeRequestSetApi
from datenstrecke.projects.apis.commits import CommitCreateApi, CommitListApi, CommitRevertApi
from datenstrecke.projects.apis.files import FileGetApi, FileListApi, FileMergeApi, FlowFileListApi
from datenstrecke.projects.apis.projects import (
    HealthGetApi,
    ProjectCreateApi,
    ProjectDeleteApi,
    ProjectGetApi,
    ProjectListApi,
    ProjectSyncApi,
    ProjectUpdateApi,
)
from datenstrecke.projects.apis.uploads import UploadCreateApi, UploadDeleteApi, UploadListApi

urlpatterns = [
    path("projects", ProjectListApi.as_view()),
    path("projects/create", ProjectCreateApi.as_view()),
    path("projects/<slug:project>", ProjectGetApi.as_view()),
    path("projects/<slug:project>/health", HealthGetApi.as_view()),
    path("projects/<slug:project>/update", ProjectUpdateApi.as_view()),
    path("projects/<slug:project>/sync", ProjectSyncApi.as_view()),
    path("projects/<slug:project>/delete", ProjectDeleteApi.as_view()),
    path("projects/<slug:project>/branches", BranchListApi.as_view()),
    path("projects/<slug:project>/branches/create", BranchCreateApi.as_view()),
    path("projects/<slug:project>/branches/update", BranchUpdateApi.as_view()),
    path("projects/<slug:project>/branches/delete", BranchDeleteApi.as_view()),
    path("projects/<slug:project>/files", FileListApi.as_view()),
    path("projects/<slug:project>/files/merge", FileMergeApi.as_view()),
    path("projects/<slug:project>/files/<path:path>", FileGetApi.as_view()),
    path("projects/<slug:project>/flow-files", FlowFileListApi.as_view()),
    path("projects/<slug:project>/history", CommitListApi.as_view()),
    path("projects/<slug:project>/commits", CommitCreateApi.as_view()),
    path("projects/<slug:project>/commits/revert", CommitRevertApi.as_view()),
    path("projects/<slug:project>/change", ChangeGetApi.as_view()),
    path("projects/<slug:project>/merge-request", MergeRequestSetApi.as_view()),
    path("projects/<slug:project>/uploads", UploadListApi.as_view()),
    path("projects/<slug:project>/uploads/create", UploadCreateApi.as_view()),
    path("projects/<slug:project>/uploads/delete", UploadDeleteApi.as_view()),
]
