<script setup lang="ts">
import Icon from './components/shared/Icon.vue'
import LibraryDialog from './components/library/LibraryDialog.vue'
import LocalUploadCenter from './components/uploads/LocalUploadCenter.vue'
import MediaDetailsDialog from './components/catalog/MediaDetailsDialog.vue'
import OriginalDownloadStatus from './components/original-download/OriginalDownloadStatus.vue'
import RemoveLibraryDialog from './components/library/RemoveLibraryDialog.vue'
import WorkspaceLayout from './components/layout/WorkspaceLayout.vue'
import AuthView from './views/account/AuthView.vue'
import CatalogView from './views/catalog/CatalogView.vue'
import JobsView from './views/library/JobsView.vue'
import LibrariesView from './views/library/LibrariesView.vue'
import SettingsView from './views/settings/SettingsView.vue'
import './styles/automation.css'
import { defineAsyncComponent } from 'vue'
import { useWorkspace } from './features/workspace/useWorkspace'
import {
  AlbumsView, AttentionView, AutoImportView, CapabilitiesView, CollectionView, ContentTasksView, DownloadsView,
  RecycleBinView, ServiceLogsView, ServiceMonitorView,
} from './routers/lazy-views'

// 播放器和阅读器依赖按需加载。
const ReaderDialog = defineAsyncComponent(
  (): Promise<typeof import('./components/reader/ReaderDialog.vue')> => import('./components/reader/ReaderDialog.vue')
)
const {
  status, user, starting, startupError, username, password, passwordConfirm, authBusy, authError, boot,
  authenticate, logout, accountRequiresLogin, view, isAdmin, isContentView, requestedDownloadId, requestedDownloadMode, requestedCollectionTaskId, requestedCollectionItems,
  requestedSourceId, requestedMappingId, showMoreNavigation, navigate, openCollectionDownload, openAttentionAction,
  contentTaskPhase, openContentTask,
  search, debouncedSearch, sort, libraryFilter, page, items, comicEntries, activeComicSeriesId, comicRefreshKey, continuing,
  total, loading, contentError, videoMode, seriesRefreshKey, requestedSeriesId, filteredLibraries, homeShelves, changePage,
  backToComics, libraries, jobs, settings, stats, metadataError, showLibraryDialog, deleting, actionBusy, activeJobs,
  refreshMetadata, libraryCreated, scanLibrary, deleteLibrary, jobAction, selected, reading, readingAutoplay,
  readingComicContinuation, imageItems, albumRefreshKey, tagsText, tagsBusy, detailError, confirmingRecycle, recycleBusy,
  recycleError, recycleUncertain, toggleFavorite, openDetails, episodeUpdated, openAlbumItem, albumsChanged,
  comicMembershipChanged, showRecycleConfirmation, cancelRecycleConfirmation, refreshAfterRecycle, inspectRecycleBin,
  recycleItem, saveTags, startReading, navigateReading, stopReading, uploadLoaded, showUploads, uploadType, pageTitle,
  pageDescription, toast, theme, showVideoSeries, showComicSeries, refreshView, retryView, openUploads, openUploadedLibrary,
  toggleTheme, clearFilters, clearCollectionTarget, openUploadSettings,
} = useWorkspace()
</script>

<template>
  <div v-if="starting" class="boot-screen">
    <div class="brand-mark"><Icon name="comic" :size="32" /></div>
    <span class="loader" />
    <p>正在打开你的内容空间…</p>
  </div>
  <div v-else-if="startupError" class="boot-screen">
    <Icon name="warning" :size="40" />
    <h1>暂时无法连接栖库</h1>
    <p>{{ startupError }}</p>
    <button class="primary-button" @click="boot">重新连接</button>
  </div>
  <AuthView
    v-else-if="!user"
    v-model:username="username"
    v-model:password="password"
    v-model:password-confirm="passwordConfirm"
    :setup-required="status.setupRequired"
    :theme="theme"
    :auth-busy="authBusy"
    :auth-error="authError"
    @toggle-theme="toggleTheme"
    @authenticate="authenticate"
  />
  <WorkspaceLayout
    v-else
    v-model:search="search"
    v-model:show-more-navigation="showMoreNavigation"
    :user="user"
    :view="view"
    :is-content-view="isContentView"
    :theme="theme"
    :is-admin="isAdmin"
    :active-job-count="activeJobs.length"
    :stats="stats"
    :page-title="pageTitle"
    :page-description="pageDescription"
    :debounced-search="debouncedSearch"
    :video-mode="videoMode"
    :total="total"
    :metadata-error="metadataError"
    :content-error="contentError"
    :upload-loaded="uploadLoaded"
    :show-uploads="showUploads"
    :reading="!!reading"
    @navigate="navigate"
    @logout="logout"
    @toggle-theme="toggleTheme"
    @add-library="showLibraryDialog = true"
    @open-uploads="openUploads"
    @refresh-view="refreshView"
    @refresh-metadata="refreshMetadata"
    @retry-view="retryView"
  >
    <CatalogView
      v-if="isContentView"
      v-model:library-filter="libraryFilter"
      v-model:sort="sort"
      v-model:page="page"
      v-model:video-mode="videoMode"
      v-model:requested-series-id="requestedSeriesId"
      :view="view"
      :user-id="user.id"
      :is-admin="isAdmin"
      :libraries="libraries"
      :filtered-libraries="filteredLibraries"
      :stats="stats"
      :has-active-jobs="activeJobs.length > 0"
      :debounced-search="debouncedSearch"
      :home-shelves="homeShelves"
      :continuing="continuing"
      :items="items"
      :comic-entries="comicEntries"
      :active-comic-series-id="activeComicSeriesId"
      :comic-refresh-key="comicRefreshKey"
      :series-refresh-key="seriesRefreshKey"
      :total="total"
      :loading="loading"
      :content-error="contentError"
      :metadata-error="metadataError"
      @navigate="navigate"
      @read="startReading"
      @details="openDetails"
      @favorite="toggleFavorite"
      @open-comic-series="showComicSeries"
      @back-to-comics="backToComics"
      @add-library="showLibraryDialog = true"
      @clear-filters="clearFilters"
      @change-page="changePage"
    >
      <template v-if="isAdmin" #home-tasks>
        <ContentTasksView
          :key="user.id"
          v-model:phase="contentTaskPhase"
          compact
          @navigate="navigate"
          @open="openContentTask"
        />
      </template>
    </CatalogView>
    <AlbumsView
      v-else-if="view === 'albums'"
      :key="user.id"
      :refresh-key="albumRefreshKey"
      @open-item="openAlbumItem"
    />
    <DownloadsView
      v-else-if="isAdmin && view === 'downloads'"
      :initial-download-id="requestedDownloadId"
      :initial-download-mode="requestedDownloadMode"
      @open-item="openDetails"
      @opened-download="requestedDownloadId = ''"
    />
    <ContentTasksView
      v-else-if="isAdmin && view === 'content-tasks'"
      :key="user.id"
      v-model:phase="contentTaskPhase"
      @navigate="navigate"
      @open="openContentTask"
    />
    <CollectionView
      v-else-if="isAdmin && view === 'collection'"
      :initial-task-id="requestedCollectionTaskId"
      :initial-task-items="requestedCollectionItems"
      :initial-source-id="requestedSourceId"
      @opened-target="clearCollectionTarget"
      @open-item="openDetails"
      @open-downloads="openCollectionDownload"
      @open-comic-series="showComicSeries"
    />
    <CapabilitiesView
      v-else-if="isAdmin && view === 'capabilities'"
      @open-sources="navigate('collection')"
      @open-imports="navigate('auto-import')"
    />
    <ServiceMonitorView v-else-if="isAdmin && view === 'monitor'" :key="user.id" @open-logs="navigate('logs')" />
    <ServiceLogsView v-else-if="isAdmin && view === 'logs'" :key="user.id" />
    <AttentionView v-else-if="isAdmin && view === 'attention'" @open="openAttentionAction" />
    <AutoImportView
      v-else-if="isAdmin && view === 'auto-import'"
      :initial-mapping-id="requestedMappingId"
      @opened="requestedMappingId = ''"
      @open-sources="navigate('collection')"
      @open-tasks="navigate('collection')"
    />
    <RecycleBinView v-else-if="isAdmin && view === 'recycle-bin'" @restored="refreshAfterRecycle" />
    <LibrariesView
      v-else-if="isAdmin && view === 'libraries'"
      :libraries="libraries"
      :metadata-error="metadataError"
      @add="showLibraryDialog = true"
      @scan="scanLibrary"
      @remove="deleting = $event"
    />
    <JobsView
      v-else-if="isAdmin && view === 'jobs'"
      :jobs="jobs"
      :libraries="libraries"
      :metadata-error="metadataError"
      @action="jobAction"
    />
    <SettingsView
      v-else-if="view === 'settings'"
      :user="user"
      :is-admin="isAdmin"
      :libraries="libraries"
      :settings="settings"
      :version="status.version"
      :theme="theme"
      @navigate="navigate"
      @require-login="accountRequiresLogin"
      @toggle-theme="toggleTheme"
      @logout="logout"
    />
  </WorkspaceLayout>
  <div v-if="user && !reading && !selected" class="original-download-page"><OriginalDownloadStatus /></div>
  <div v-if="toast" class="toast" role="status"><Icon name="info" :size="18" />{{ toast }}</div>
  <LibraryDialog
    v-if="showLibraryDialog && user && isAdmin"
    @close="showLibraryDialog = false"
    @created="libraryCreated"
  />
  <LocalUploadCenter
    v-if="uploadLoaded && user && isAdmin"
    :visible="showUploads"
    :initial-type="uploadType"
    @close="showUploads = false"
    @open-library="openUploadedLibrary"
    @open-settings="openUploadSettings"
  />
  <MediaDetailsDialog
    v-if="selected && user"
    v-model:tags-text="tagsText"
    :selected="selected"
    :user-id="user.id"
    :is-admin="isAdmin"
    :tags-busy="tagsBusy"
    :detail-error="detailError"
    :confirming-recycle="confirmingRecycle"
    :recycle-busy="recycleBusy"
    :recycle-error="recycleError"
    :recycle-uncertain="recycleUncertain"
    @close="selected = null"
    @read="startReading"
    @favorite="toggleFavorite"
    @save-tags="saveTags"
    @confirm-recycle="showRecycleConfirmation"
    @cancel-recycle="cancelRecycleConfirmation"
    @inspect-recycle-bin="inspectRecycleBin"
    @recycle="recycleItem"
    @comic-membership-changed="comicMembershipChanged"
    @albums-changed="albumsChanged"
    @episode-updated="episodeUpdated"
    @open-comic-series="showComicSeries"
    @open-video-series="showVideoSeries"
  />
  <RemoveLibraryDialog
    v-if="deleting && isAdmin"
    :library="deleting"
    :busy="actionBusy"
    @close="deleting = null"
    @confirm="deleteLibrary"
  />
  <ReaderDialog
    v-if="reading && user"
    :key="`${user.id}-${reading.id}`"
    :item="reading"
    :image-items="imageItems"
    :autoplay="readingAutoplay"
    :comic-continuation="readingComicContinuation"
    @close="stopReading"
    @navigate="navigateReading"
  />
</template>

<style scoped>
.original-download-page {
  position: fixed;
  right: 24px;
  bottom: 20px;
  width: min(520px, calc(100vw - 48px));
  z-index: 40;
}
@media (max-width: 700px) {
  .original-download-page {
    right: 12px;
    bottom: 82px;
    width: calc(100vw - 24px);
  }
}
</style>
