<template>
  <div class="stat-card">
    <div class="stat-icon">{{ icon }}</div>
    <div class="stat-content">
      <span class="stat-title">{{ title }}</span>
      <span class="stat-value">{{ formattedValue }}</span>
      <span v-if="trend !== undefined" class="stat-trend" :class="trendClass">
        {{ trend >= 0 ? '\u25B2' : '\u25BC' }} {{ Math.abs(trend).toFixed(1) }}%
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  title: string
  value: number | string
  icon: string
  trend?: number
  suffix?: string
}>()

const formattedValue = computed(() => {
  if (typeof props.value === 'string') return props.value
  if (props.suffix === 's') return props.value.toFixed(2) + 's'
  if (props.suffix === '%') return props.value.toFixed(1) + '%'
  if (props.value >= 1000000) return (props.value / 1000000).toFixed(1) + 'M'
  if (props.value >= 1000) return (props.value / 1000).toFixed(1) + 'K'
  return props.value.toString()
})

const trendClass = computed(() => ({
  'trend-up': props.trend !== undefined && props.trend >= 0,
  'trend-down': props.trend !== undefined && props.trend < 0
}))
</script>

<style scoped>
.stat-card {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 24px;
  display: flex;
  align-items: center;
  gap: 16px;
  transition: transform 0.2s, box-shadow 0.2s;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
}

.stat-icon {
  font-size: 32px;
  width: 56px;
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-bg);
  border-radius: 12px;
}

.stat-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-title {
  font-size: 13px;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  font-weight: 500;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1;
}

.stat-trend {
  font-size: 12px;
  font-weight: 600;
}

.trend-up {
  color: var(--status-success);
}

.trend-down {
  color: var(--status-failure);
}
</style>
