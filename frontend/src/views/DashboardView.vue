<template>
  <div class="dashboard">
    <!-- Header -->
    <header class="page-header">
      <div class="header-content">
        <div>
          <h1 class="page-title">项目</h1>
          <p class="page-subtitle">管理和查看你的 AI 生成项目</p>
        </div>
        <el-button type="primary" size="large" @click="router.push('/chat')" class="create-btn">
          <el-icon><Plus /></el-icon> 新建项目
        </el-button>
      </div>
    </header>

    <!-- Filters -->
    <div class="filters">
      <el-input
        v-model="searchText"
        placeholder="搜索项目名称或需求..."
        size="large"
        clearable
        class="search-input"
        @input="onSearchInput"
        @clear="onSearchInput"
      >
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <div class="filter-tags">
        <button
          v-for="filter in statusFilters"
          :key="filter.value"
          class="filter-tag"
          :class="{ active: statusFilter === filter.value }"
          @click="onStatusChange(filter.value)"
        >
          {{ filter.label }}
        </button>
      </div>
    </div>

    <!-- Project Grid -->
    <div class="project-grid" v-loading="loading">
      <div
        v-for="project in projects"
        :key="project.project_id"
        class="project-card"
        @click="router.push(`/chat/${project.project_id}`)"
      >
        <div class="card-header">
          <div class="card-status" :class="statusClass(project.status)">
            <span class="status-dot"></span>
            {{ statusLabel(project.status) }}
          </div>
          <div class="card-actions" @click.stop>
            <el-dropdown trigger="click">
              <el-icon class="action-icon"><MoreFilled /></el-icon>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click="router.push(`/chat/${project.project_id}`)">
                    <el-icon><ChatDotRound /></el-icon> 继续对话
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push(`/projects/${project.project_id}`)">
                    <el-icon><View /></el-icon> 查看详情
                  </el-dropdown-item>
                  <el-dropdown-item @click="handleDownload(project.project_id)">
                    <el-icon><Download /></el-icon> 下载代码
                  </el-dropdown-item>
                  <el-dropdown-item divided @click="handleArchive(project.project_id)">
                    <el-icon><Delete /></el-icon> 归档项目
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>

        <h3 class="card-title">{{ project.project_name }}</h3>
        <p class="card-desc">{{ project.requirement_summary || '暂无描述' }}</p>

        <div class="card-tech" v-if="project.tech_stack && Object.keys(project.tech_stack).length">
          <span
            v-for="(val, key) in project.tech_stack"
            :key="key"
            class="tech-badge"
          >
            {{ val }}
          </span>
        </div>

        <div class="card-footer">
          <div class="card-meta">
            <span class="meta-item" v-if="project.file_count">
              <el-icon><Document /></el-icon> {{ project.file_count }} 文件
            </span>
            <span class="meta-item" v-if="project.duration_seconds">
              <el-icon><Timer /></el-icon> {{ formatDuration(project.duration_seconds) }}
            </span>
          </div>
          <span class="card-time">{{ formatTime(project.created_at) }}</span>
        </div>
      </div>

      <!-- Empty State -->
      <div v-if="!loading && projects.length === 0" class="empty-state">
        <div class="empty-icon">
          <el-icon :size="48"><FolderOpened /></el-icon>
        </div>
        <h3>还没有项目</h3>
        <p>创建你的第一个 AI 生成项目</p>
        <el-button type="primary" @click="router.push('/chat')">开始创建</el-button>
      </div>
    </div>

    <!-- Pagination -->
    <div class="pagination-wrapper" v-if="total > pageSize">
      <el-pagination
        background
        layout="prev, pager, next"
        :total="total"
        :page-size="pageSize"
        :current-page="currentPage"
        @current-change="onPageChange"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { listProjects, downloadProject, archiveProject } from '@/api/project'
import type { Project } from '@/types'

const router = useRouter()
const projects = ref<Project[]>([])
const loading = ref(false)
const searchText = ref('')
const statusFilter = ref('')
const currentPage = ref(1)
const pageSize = ref(12)
const total = ref(0)
let searchTimer: ReturnType<typeof setTimeout> | null = null

const statusFilters = [
  { label: '全部', value: '' },
  { label: '已完成', value: 'completed' },
  { label: '进行中', value: 'running' },
  { label: '失败', value: 'failed' },
]

async function fetchProjects() {
  loading.value = true
  try {
    const { data } = await listProjects({
      page: currentPage.value,
      page_size: pageSize.value,
      status: statusFilter.value || undefined,
      search: searchText.value || undefined,
      sort_by: 'created_at',
      sort_order: 'desc',
    })
    projects.value = data.projects || []
    total.value = data.total || 0
  } catch {} finally {
    loading.value = false
  }
}

function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    currentPage.value = 1
    fetchProjects()
  }, 300)
}

function onStatusChange(val: string) {
  statusFilter.value = val
  currentPage.value = 1
  fetchProjects()
}

function onPageChange(page: number) {
  currentPage.value = page
  fetchProjects()
}

function statusClass(status?: string) {
  switch (status) {
    case 'completed': return 'status-success'
    case 'running': return 'status-warning'
    case 'failed': return 'status-error'
    default: return 'status-info'
  }
}

function statusLabel(status?: string) {
  switch (status) {
    case 'completed': return '已完成'
    case 'running': return '生成中'
    case 'failed': return '失败'
    case 'pending': return '等待中'
    default: return '未知'
  }
}

function formatDuration(seconds: number) {
  if (seconds < 60) return `${Math.round(seconds)}秒`
  return `${Math.round(seconds / 60)}分钟`
}

function formatTime(time?: string) {
  if (!time) return ''
  const date = new Date(time)
  const now = new Date()
  const diff = now.getTime() - date.getTime()
  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`
  return date.toLocaleDateString('zh-CN')
}

async function handleDownload(projectId: string) {
  try {
    const response = await downloadProject(projectId)
    const blob = new Blob([response.data], { type: 'application/zip' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${projectId}.zip`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('下载成功')
  } catch {
    ElMessage.error('下载失败')
  }
}

async function handleArchive(projectId: string) {
  try {
    await archiveProject(projectId)
    ElMessage.success('项目已归档')
    fetchProjects()
  } catch {
    ElMessage.error('归档失败')
  }
}

onMounted(() => {
  fetchProjects()
})

// ★ B27 修复：搜索防抖 timer 在卸载时必须清理，避免切走页面后仍发请求
onUnmounted(() => {
  if (searchTimer) {
    clearTimeout(searchTimer)
    searchTimer = null
  }
})
</script>

<style scoped>
.dashboard {
  padding: var(--space-8);
  max-width: 1200px;
  margin: 0 auto;
}

/* Header */
.page-header {
  margin-bottom: var(--space-8);
}

.header-content {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
}

.page-title {
  font-size: var(--text-2xl);
  font-weight: var(--weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.page-subtitle {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.create-btn {
  height: 44px;
  padding: 0 var(--space-6);
  font-weight: var(--weight-semibold);
  background: var(--gradient-accent) !important;
  border: none !important;
}

/* Filters */
.filters {
  display: flex;
  gap: var(--space-4);
  margin-bottom: var(--space-6);
  flex-wrap: wrap;
}

.search-input {
  flex: 1;
  min-width: 240px;
}

.filter-tags {
  display: flex;
  gap: var(--space-2);
}

.filter-tag {
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-full);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.filter-tag:hover {
  border-color: var(--color-border-hover);
  color: var(--color-text-primary);
}

.filter-tag.active {
  background: var(--color-accent-subtle);
  border-color: var(--color-accent);
  color: var(--color-accent);
}

/* Project Grid */
.project-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-4);
  min-height: 200px;
}

.project-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-5);
  cursor: pointer;
  transition: all var(--transition-base);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.project-card:hover {
  border-color: var(--color-border-hover);
  transform: translateY(-2px);
  box-shadow: var(--shadow-lg);
}

/* Card Header */
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-status {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-full);
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.status-success {
  background: var(--color-success-subtle);
  color: var(--color-success);
}

.status-success .status-dot {
  background: var(--color-success);
}

.status-warning {
  background: var(--color-warning-subtle);
  color: var(--color-warning);
}

.status-warning .status-dot {
  background: var(--color-warning);
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.status-error {
  background: var(--color-error-subtle);
  color: var(--color-error);
}

.status-error .status-dot {
  background: var(--color-error);
}

.status-info {
  background: var(--color-info-subtle);
  color: var(--color-info);
}

.status-info .status-dot {
  background: var(--color-info);
}

.action-icon {
  color: var(--color-text-tertiary);
  cursor: pointer;
  padding: var(--space-1);
  border-radius: var(--radius-sm);
  transition: all var(--transition-fast);
}

.action-icon:hover {
  background: var(--color-surface-hover);
  color: var(--color-text-primary);
}

/* Card Content */
.card-title {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  line-height: var(--leading-tight);
}

.card-desc {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: var(--leading-normal);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* Tech Badges */
.card-tech {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.tech-badge {
  font-size: var(--text-xs);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  font-weight: var(--weight-medium);
}

/* Card Footer */
.card-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: auto;
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-border);
}

.card-meta {
  display: flex;
  gap: var(--space-4);
}

.meta-item {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}

.card-time {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}

/* Empty State */
.empty-state {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-12);
  text-align: center;
}

.empty-icon {
  color: var(--color-text-tertiary);
  margin-bottom: var(--space-4);
}

.empty-state h3 {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.empty-state p {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-6);
}

/* Pagination */
.pagination-wrapper {
  display: flex;
  justify-content: center;
  margin-top: var(--space-8);
}

/* Responsive */
@media (max-width: 768px) {
  .dashboard {
    padding: var(--space-4);
  }

  .header-content {
    flex-direction: column;
    gap: var(--space-4);
  }

  .create-btn {
    width: 100%;
  }

  .project-grid {
    grid-template-columns: 1fr;
  }
}
</style>
