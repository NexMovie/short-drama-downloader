<template>
  <div class="min-h-screen bg-gray-50 dark:bg-base-200 text-gray-900 dark:text-gray-100 transition-colors duration-300 font-sans px-4 md:px-6">
    <!-- Header/Search Area (Hyper-Rounded Tech) -->
    <div class="bg-white dark:bg-[#161618] rounded-b-[3rem] p-8 shadow-sm border-x border-b border-gray-100 dark:border-white/5 mb-8">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-8">
        <div class="flex items-center gap-6">
          <div class="w-16 h-16 bg-gradient-to-br from-purple-500 to-pink-600 rounded-2xl flex items-center justify-center shadow-2xl shadow-purple-500/20">
            <Film :size="32" class="text-white" />
          </div>
          <div class="space-y-1">
            <h1 class="text-3xl font-bold tracking-tight text-gray-900 dark:text-white">Video Browser</h1>
            <p class="text-[11px] font-medium text-gray-500 dark:text-gray-400">OFFICIAL CONTENT HUB</p>
          </div>
        </div>

        <div class="flex items-center gap-4 flex-1 max-w-2xl">
          <!-- Platform Service (Sora Pill Style) -->
          <div class="flex bg-gray-100 dark:bg-white/5 p-1 rounded-2xl border border-gray-200 dark:border-white/10">
            <button 
              v-for="service in services" 
              :key="service"
              @click="selectService(service)"
              class="px-8 py-2.5 rounded-xl text-xs font-bold transition-all"
              :class="activeService === service 
                ? 'bg-white dark:bg-white/10 text-gray-900 dark:text-white shadow-sm' 
                : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'"
            >
              {{ service }}
            </button>
          </div>

          <!-- Search Input (Clean Pill) -->
          <div class="relative flex-1 group">
            <Search class="absolute left-5 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-purple-500 transition-colors" :size="18" />
            <input 
              v-model="searchQuery"
              type="text" 
              placeholder="Search cinematic title..." 
              class="w-full bg-gray-100 dark:bg-white/5 border border-transparent focus:border-purple-500/30 rounded-2xl py-3.5 pl-12 pr-6 text-sm font-medium outline-none transition-all placeholder:text-gray-400 text-gray-900 dark:text-white"
            />
          </div>
        </div>
      </div>

      <!-- Filters & Categories -->
      <div class="mt-8 pt-8 border-t border-gray-100 dark:border-white/5 space-y-6">
        <!-- Language Filter -->
        <div class="flex items-center gap-3 overflow-x-auto scrollbar-hide pb-2">
          <button 
            v-for="lang in languages" 
            :key="lang"
            @click="selectLanguage(lang)"
            class="px-6 py-2.5 rounded-xl text-[10px] font-bold uppercase transition-all whitespace-nowrap border"
            :class="activeLanguage === lang 
              ? 'bg-purple-600 text-white border-purple-600 shadow-lg shadow-purple-500/20' 
              : 'bg-white dark:bg-white/5 border-gray-100 dark:border-white/10 text-gray-500 hover:text-purple-500 dark:hover:text-purple-400'"
          >
            {{ lang }}
          </button>
        </div>

        <!-- Category Navigation -->
        <div v-if="data.shelves.length" class="flex items-center gap-3 overflow-x-auto scrollbar-hide px-1">
          <button 
            v-for="shelf in data.shelves" 
            :key="shelf.name"
            @click="handleBrowseByCategory(shelf)"
            class="px-5 py-2.5 rounded-xl text-[9px] font-extrabold uppercase transition-all whitespace-nowrap border bg-white dark:bg-white/5 border-gray-100 dark:border-white/10 text-gray-500 hover:text-purple-500 hover:border-purple-500/30"
          >
            {{ shelf.name }}
          </button>
        </div>
      </div>
    </div>

    <!-- Main Content -->
    <div class="pb-24 pt-8">
      <!-- Loading State -->
      <div v-if="loading && !data.shelves.length" class="flex flex-col items-center justify-center py-48 gap-8">
        <div class="relative">
          <div class="w-16 h-16 border-4 border-purple-500/10 border-t-purple-500 rounded-full animate-spin"></div>
        </div>
        <p class="text-[10px] font-bold uppercase tracking-[0.3em] text-purple-500 animate-pulse">Initializing Streams...</p>
      </div>

      <!-- MovieBox Coming Soon -->
      <div v-else-if="activeService === 'MovieBox'" class="px-8 flex flex-col items-center justify-center py-32 bg-white dark:bg-[#161618] mx-8 rounded-[3rem] border border-gray-100 dark:border-white/5 shadow-2xl">
        <div class="w-32 h-32 bg-purple-500/10 rounded-3xl flex items-center justify-center mb-10 border border-purple-500/20 shadow-inner">
           <Film :size="64" class="text-purple-500" />
        </div>
        <h2 class="text-5xl font-bold tracking-tight mb-4 text-gray-900 dark:text-white">MovieBox</h2>
        <div class="bg-gradient-to-r from-purple-500 to-pink-500 px-12 py-3 rounded-2xl shadow-2xl shadow-purple-500/40 mb-8">
           <p class="text-[10px] font-bold text-white tracking-[0.3em] uppercase">Coming Soon</p>
        </div>
        <p class="text-gray-500 dark:text-gray-400 text-lg max-w-md text-center leading-relaxed font-medium">Elevating your cinematic experience with global favorites. Arriving very soon.</p>
      </div>

      <!-- Content Experience (Default View) -->
      <div v-else class="space-y-24">
        <!-- Hero Banner Section (Super Rounded) -->
        <section v-if="data.banners.length" class="relative mx-4 overflow-hidden rounded-[3.5rem] group border border-white/10 shadow-[0_32px_64px_-16px_rgba(0,0,0,0.5)] bg-[#161618]">
          <div v-for="(banner, idx) in [data.banners[0]]" :key="idx" class="relative h-[65vh] min-h-[500px]">
            <img :src="banner.image" class="w-full h-full object-cover transition-transform duration-[2000ms] group-hover:scale-105" alt="Hero" />
            <!-- Cinematic Dark Overlay -->
            <div class="absolute inset-0 bg-gradient-to-t from-[#0A0A0B] via-transparent to-transparent"></div>
            <div class="absolute inset-0 bg-black/20"></div>
            
            <div class="absolute bottom-16 left-16 right-16 flex flex-col items-start gap-8">
              <div class="flex items-center gap-4">
                <span class="px-5 py-2 bg-gradient-to-r from-purple-600 to-pink-600 text-white rounded-xl text-[10px] font-bold uppercase shadow-2xl">Trending Now</span>
                <span class="bg-black/40 backdrop-blur-xl px-5 py-2 rounded-xl text-[10px] font-bold uppercase text-white border border-white/10 tracking-widest">Premium Sync</span>
              </div>
              <h1 class="text-6xl md:text-8xl font-black tracking-tight leading-[0.9] text-white max-w-4xl uppercase">
                {{ banner.title }}
              </h1>
              <div class="flex flex-wrap items-center gap-4 pt-4">
                <button @click="handleAddToDownload(banner)" class="px-10 py-4 bg-white text-gray-900 rounded-2xl font-bold uppercase text-[10px] tracking-widest hover:bg-gray-50 transition-all flex items-center gap-2 shadow-2xl active:scale-95">
                  <Play :size="16" fill="currentColor" /> Stream
                </button>
                <button @click="handleAddToDownload(banner)" class="px-10 py-4 bg-white/10 backdrop-blur-xl text-white rounded-2xl font-bold uppercase text-[10px] tracking-widest border border-white/20 hover:bg-white/20 transition-all flex items-center gap-2 shadow-xl active:scale-95">
                  <Plus :size="16" stroke-width="3" /> Save
                </button>
                <button @click="handleBrowseByCategory({ name: banner.title, url: banner.url })" class="px-10 py-4 bg-purple-600/20 backdrop-blur-xl text-purple-400 rounded-2xl font-bold uppercase text-[10px] tracking-widest border border-purple-500/30 hover:bg-purple-600 hover:text-white transition-all flex items-center gap-2 shadow-xl active:scale-95">
                   Browse all
                </button>
              </div>
            </div>
          </div>
        </section>

        <!-- Dynamic Shelves -->
        <section v-for="shelf in data.shelves" :key="shelf.name" class="px-4 space-y-10">
          <div class="flex items-center justify-between px-6">
            <div class="flex items-center gap-4">
              <div class="w-3 h-3 bg-gradient-to-br from-purple-500 to-pink-500 rounded-full shadow-[0_0_15px_rgba(168,85,247,0.5)]"></div>
              <h3 class="text-3xl font-bold tracking-tight text-gray-900 dark:text-white uppercase">{{ shelf.name }}</h3>
              <span class="text-[10px] font-bold text-gray-400 dark:text-white/20 uppercase tracking-[0.3em] ml-4">{{ shelf.items.length }}</span>
            </div>
            <button 
              @click="handleBrowseByCategory(shelf)"
              class="text-[10px] font-extrabold uppercase tracking-[0.2em] text-purple-500 hover:text-white hover:bg-purple-500 border border-purple-500/30 px-8 py-2.5 rounded-2xl transition-all shadow-sm active:scale-95"
            >
              Browse all
            </button>
          </div>
          
          <div class="flex gap-8 overflow-x-auto pb-12 scrollbar-hide px-6">
            <div 
              v-for="item in shelf.items" 
              :key="item.id"
              @click="handleAddToDownload(item)"
              class="relative flex-none w-[180px] group cursor-pointer"
            >
              <!-- Hyper Rounded Card -->
              <div class="relative aspect-[180/260] overflow-hidden rounded-[2.5rem] bg-[#161618] border border-white/5 shadow-2xl transition-all duration-700 group-hover:-translate-y-4 group-hover:shadow-cyan-500/20 group-hover:border-cyan-500/50">
                <img :src="item.thumbnail" class="w-full h-full object-cover transition-transform duration-1000 group-hover:scale-110" alt="Poster" @error="handleImageError" />
                
                <div class="absolute inset-0 bg-gradient-to-t from-black via-transparent to-transparent opacity-80"></div>
                
                <!-- Episode Tag -->
                <div class="absolute top-5 left-5 bg-white/90 dark:bg-purple-600 px-4 py-2 rounded-xl text-[9px] font-bold uppercase text-purple-600 dark:text-white shadow-lg">
                  {{ item.episodes }} EPS
                </div>

                <!-- Hover Multiplier Icon -->
                <div class="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all duration-500">
                    <div class="w-14 h-14 bg-white/10 backdrop-blur-2xl text-white rounded-full flex items-center justify-center shadow-2xl border border-white/20 transform scale-50 group-hover:scale-100 transition-transform">
                        <Plus :size="28" stroke-width="3" />
                    </div>
                </div>

                <!-- Inline Info -->
                <div class="absolute bottom-6 left-6 right-6">
                  <h4 class="text-[13px] font-bold leading-tight text-white drop-shadow-2xl line-clamp-2 tracking-tight uppercase">
                    {{ item.title }}
                  </h4>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue';
import { Search, Plus, Film, Play, Star } from 'lucide-vue-next';
import { BrowseService, type BrowseItem } from '../services/api/browse.service';
import { useRouter } from 'vue-router';
import { useBrowseStore } from '../stores/browseStore';

const browseStore = useBrowseStore();
const router = useRouter();
const services = ref<string[]>([
  'ReelShort', 'ShortFlix', 'DramaBox', 'NetShort', 'ShortMax', 'GoodShort', 'FlexTV'
]);
const languages = ref<string[]>([]);
const activeService = ref('ReelShort');
const activeLanguage = ref('English');

interface UIState {
  banners: any[];
  shelves: { name: string; items: BrowseItem[]; more_url?: string }[];
}

const data = ref<UIState>({
  banners: [],
  shelves: []
});

const loading = ref(true);
const searchQuery = ref('');

const fetchMetadata = async () => {
  try {
    const [l, s] = await Promise.all([
      BrowseService.getLanguages(),
      BrowseService.getServices()
    ]);
    languages.value = l;
    if (s && s.length) {
      services.value = s;
    }
  } catch (error) {
    console.error('Failed to fetch metadata:', error);
    languages.value = ['English', 'Indonesian', 'Spanish', 'Portuguese', 'German', 'French', 'Filipino', 'Thai', 'Vietnamese', 'Korean', 'Japanese', 'Malay', 'Chinese'];
  }
};

const fetchData = async () => {
  loading.value = true;
  try {
    const result = await BrowseService.getBrowseList(activeService.value, activeLanguage.value) as any;
    data.value = {
      banners: result.banners || [],
      shelves: result.shelves || []
    };
  } catch (error) {
    console.error('Failed to fetch browse list:', error);
    data.value = { banners: [], shelves: [] };
  } finally {
    loading.value = false;
  }
};

const selectService = (service: string) => {
  activeService.value = service;
};

const selectLanguage = (lang: string) => {
  activeLanguage.value = lang;
};

const handleBrowseByCategory = (shelf: { name: string; url?: string; more_url?: string; items?: BrowseItem[] }) => {
  const url = shelf.url || shelf.more_url;
  if (!url) return;
  
  // Instant load into store
  browseStore.setActiveShelf({ 
    name: shelf.name, 
    items: shelf.items || [], 
    url: url 
  });
  
  router.push({
    name: 'VideoCategory',
    query: {
      url: url,
      name: shelf.name,
      service: activeService.value
    }
  });
};

const handleAddToDownload = (item: any) => {
  if (!item.url) return;
  router.push({
    path: '/reelshort',
    query: { url: item.url }
  });
};

const formatStat = (val: string | number | undefined) => {
  if (!val) return '0';
  const num = typeof val === 'string' ? parseInt(val.replace(/\D/g, '')) : val;
  if (isNaN(num)) return val;
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
  return num.toString();
};

const handleImageError = (e: any) => {
  e.target.src = 'https://placehold.co/400x600/f8fafc/cbd5e1?text=Drama+Poster+Missing';
};

watch([activeService, activeLanguage], () => {
  fetchData();
});

onMounted(() => {
  fetchMetadata();
  fetchData();
});
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap');

.font-sans {
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
}

.scrollbar-hide::-webkit-scrollbar {
  display: none;
}
.scrollbar-hide {
  -ms-overflow-style: none;
  scrollbar-width: none;
}

section {
  animation: slideIn 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}

@keyframes slideIn {
  from { opacity: 0; transform: translateY(30px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
