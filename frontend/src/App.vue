<template>
  <div class="app-layout">
    <aside class="sidebar">
      <div class="sidebar-logo">
        <span class="logo-icon">\u2B24</span>
        <span class="logo-text">TaskOrbit</span>
      </div>
      <nav class="sidebar-nav">
        <router-link to="/" class="nav-item" exact-active-class="active">
          <span class="nav-icon">\u2302</span>
          <span class="nav-label">Dashboard</span>
        </router-link>
        <router-link to="/workers" class="nav-item" active-class="active">
          <span class="nav-icon">\u2699</span>
          <span class="nav-label">Workers</span>
        </router-link>
        <router-link to="/tasks" class="nav-item" active-class="active">
          <span class="nav-icon">\u2630</span>
          <span class="nav-label">Tasks</span>
        </router-link>
        <router-link to="/timeline" class="nav-item" active-class="active">
          <span class="nav-icon">\u23F1</span>
          <span class="nav-label">Timeline</span>
        </router-link>
        <router-link to="/analytics" class="nav-item" active-class="active">
          <span class="nav-icon">\u2237</span>
          <span class="nav-label">Analytics</span>
        </router-link>
      </nav>
      <div class="sidebar-footer">
        <span class="version">v1.0.0</span>
      </div>
    </aside>
    <main class="main-content">
      <header class="top-bar">
        <h1 class="page-title">{{ currentPageTitle }}</h1>
        <div class="top-bar-right">
          <span class="connection-status" :class="{ connected: isConnected }">
            {{ isConnected ? '\u25CF Connected' : '\u25CB Disconnected' }}
          </span>
        </div>
      </header>
      <div class="content-area">
        <router-view />
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const isConnected = ref(true)

const currentPageTitle = computed(() => {
  const name = route.name as string
  const map: Record<string, string> = {
    dashboard: 'Dashboard',
    workers: 'Workers',
    tasks: 'Tasks',
    'task-detail': 'Task Detail',
    timeline: 'Timeline',
    analytics: 'Analytics'
  }
  return map[name] || 'TaskOrbit'
})
</script>

<style>
:root {
  --bg-primary: #0f172a;
  --bg-secondary: #1e293b;
  --bg-tertiary: #334155;
  --card-bg: #1e293b;
  --border-color: #334155;
  --text-primary: #e2e8f0;
  --text-secondary: #94a3b8;
  --accent-color: #3b82f6;
  --accent-bg: rgba(59, 130, 246, 0.15);
  --status-success: #10b981;
  --status-failure: #ef4444;
  --status-running: #3b82f6;
  --status-pending: #6b7280;
  --status-warning: #f59e0b;
  --sidebar-width: 240px;
}

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  background: var(--bg-primary);
  color: var(--text-primary);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}

::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

::-webkit-scrollbar-track {
  background: var(--bg-primary);
}

::-webkit-scrollbar-thumb {
  background: var(--bg-tertiary);
  border-radius: 3px;
}
</style>

<style scoped>
.app-layout {
  display: flex;
  min-height: 100vh;
}

.sidebar {
  width: var(--sidebar-width);
  background: var(--bg-secondary);
  border-right: 1px solid var(--border-color);
  display: flex;
  flex-direction: column;
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  z-index: 50;
}

.sidebar-logo {
  padding: 24px 20px;
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid var(--border-color);
}

.logo-icon {
  color: var(--accent-color);
  font-size: 20px;
}

.logo-text {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}

.sidebar-nav {
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 14px;
  font-weight: 500;
  transition: background 0.15s, color 0.15s;
}

.nav-item:hover {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

.nav-item.active {
  background: var(--accent-bg);
  color: var(--accent-color);
}

.nav-icon {
  font-size: 18px;
  width: 24px;
  text-align: center;
}

.sidebar-footer {
  padding: 16px 20px;
  border-top: 1px solid var(--border-color);
}

.version {
  font-size: 12px;
  color: var(--text-secondary);
}

.main-content {
  flex: 1;
  margin-left: var(--sidebar-width);
  display: flex;
  flex-direction: column;
}

.top-bar {
  height: 64px;
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 32px;
  position: sticky;
  top: 0;
  z-index: 40;
}

.page-title {
  font-size: 18px;
  font-weight: 600;
}

.top-bar-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.connection-status {
  font-size: 12px;
  color: var(--status-failure);
  font-weight: 500;
}

.connection-status.connected {
  color: var(--status-success);
}

.content-area {
  padding: 32px;
  flex: 1;
}
</style>
