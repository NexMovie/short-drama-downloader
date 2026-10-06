<!-- src/pages/ShortsLibrary/components/ShortsLibrarySidebar.vue -->
<template>
  <div class="w-full lg:w-64 flex flex-col gap-4">
    <div class="bg-white dark:bg-base-300 rounded-3xl p-4 shadow-sm border border-gray-100 dark:border-base-100 space-y-1">
      <p class="text-[9px] font-black text-gray-400 uppercase tracking-widest px-3 mb-2">Video Providers</p>
      
      <button v-for="provider in providers" :key="provider.value"
              @click="$emit('category', 'provider', provider.value)"
              class="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all group"
              :class="categoryType === 'provider' && categoryValue === provider.value ? 'bg-red-50 text-red-600 dark:bg-red-900/10' : 'text-gray-500 hover:bg-gray-50 dark:hover:bg-base-200'">
        <div class="w-8 h-8 rounded-lg flex items-center justify-center transition-all"
             :class="categoryType === 'provider' && categoryValue === provider.value ? 'bg-red-500 text-white' : 'bg-gray-100 dark:bg-base-100 group-hover:bg-red-100'">
          <component :is="provider.icon" :size="16" />
        </div>
        <span class="text-xs font-bold">{{ provider.label }}</span>
      </button>

      <div class="h-4"></div>
      <p class="text-[9px] font-black text-gray-400 uppercase tracking-widest px-3 mb-2">Platforms</p>
      
      <button v-for="platform in platforms" :key="platform.value"
              @click="$emit('category', 'platform', platform.value)"
              class="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all group"
              :class="categoryType === 'platform' && categoryValue === platform.value ? 'bg-blue-50 text-blue-600 dark:bg-blue-900/10' : 'text-gray-500 hover:bg-gray-50 dark:hover:bg-base-200'">
        <div class="w-8 h-8 rounded-lg flex items-center justify-center transition-all"
             :class="categoryType === 'platform' && categoryValue === platform.value ? platform.activeBg : 'bg-gray-100 dark:bg-base-100'">
          <component :is="platform.icon" :size="16" />
        </div>
        <span class="text-xs font-bold">{{ platform.label }}</span>
      </button>

      <!-- Total Stat Box -->
      <div class="mt-8 p-6 bg-gradient-to-br from-gray-50 to-gray-100 dark:from-base-200 dark:to-base-100 rounded-[32px] border border-gray-100 dark:border-base-100 shadow-sm relative overflow-hidden group">
        <p class="text-[10px] font-black text-gray-400 uppercase tracking-widest mb-2 px-1">Total Records</p>
        <div class="flex items-end gap-2 px-1">
          <span class="text-3xl font-black text-gray-900 dark:text-base-content leading-none">{{ totalRecords }}</span>
          <span class="text-[10px] font-bold text-green-500 uppercase pb-1">Videos</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Wind, Clapperboard, Youtube, Music2, Facebook, Mic2 } from "lucide-vue-next";

defineProps<{
  categoryType: string | null;
  categoryValue: string | null;
  totalRecords: number;
}>();

defineEmits(['category']);

const providers = [
  { label: 'Sora', value: 'sora', icon: Wind },
  { label: 'ReelShort', value: 'reelshort', icon: Clapperboard },
  { label: 'Dub', value: 'dub', icon: Mic2 },
];

const platforms = [
  { label: 'YouTube', value: 'youtube', icon: Youtube, activeBg: 'bg-red-500 text-white' },
  { label: 'TikTok', value: 'tiktok', icon: Music2, activeBg: 'bg-black text-white' },
  { label: 'Facebook', value: 'facebook', icon: Facebook, activeBg: 'bg-blue-600 text-white' },
];
</script>
