<template>
  <div class="min-h-screen bg-gray-50 dark:bg-base-200 text-gray-900 dark:text-gray-100 transition-colors duration-300 font-sans selection:bg-purple-500/30">
    <!-- Header Section -->
    <div class="bg-white dark:bg-[#161618] rounded-b-[3rem] p-8 shadow-sm border-x border-b border-gray-100 dark:border-white/5 mb-8">
      <div class="max-w-7xl mx-auto flex items-center justify-between">
        <div class="flex items-center gap-6">
          <button @click="router.back()" class="w-12 h-12 bg-gray-100 dark:bg-white/5 rounded-2xl flex items-center justify-center border border-gray-200 dark:border-white/10 text-gray-600 dark:text-gray-400 hover:text-purple-500 transition-all shadow-sm active:scale-95">
             <ArrowLeft :size="20" />
          </button>
          <div class="space-y-1">
            <h1 class="text-4xl font-black tracking-tighter text-gray-900 dark:text-white uppercase leading-none">{{ categoryName || 'Collection' }}</h1>
            <p v-if="items.length" class="text-[10px] font-bold text-purple-500 uppercase tracking-[0.2em] mt-1">
              About {{ totalResults || items.length }} Cinematic Masterpieces
              <span class="ml-2 text-gray-400 dark:text-gray-600">• Page {{ currentPage }}</span>
            </p>
          </div>
        </div>

        <!-- Search in Category -->
        <div class="hidden md:flex items-center gap-4 flex-1 max-w-md ml-12">
           <div class="relative w-full group">
              <Search class="absolute left-5 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-purple-500 transition-colors" :size="18" />
              <input 
                v-model="searchQuery"
                type="text" 
                placeholder="Filter results..." 
                class="w-full bg-gray-100 dark:bg-white/5 border border-transparent focus:border-purple-500/30 rounded-2xl py-3 pl-12 pr-6 text-sm font-medium outline-none transition-all placeholder:text-gray-400 text-gray-900 dark:text-white"
              />
           </div>
        </div>
      </div>
    </div>

    <!-- Main Content Grid -->
    <div class="max-w-7xl mx-auto px-6 py-6 pb-12">
      <!-- Loading State -->
      <div v-if="loading" class="flex flex-col items-center justify-center py-48 gap-8">
        <div class="relative">
          <div class="w-16 h-16 border-4 border-purple-500/10 border-t-purple-500 rounded-full animate-spin"></div>
        </div>
        <p class="text-[10px] font-bold uppercase tracking-[0.3em] text-purple-500 animate-pulse">Initializing Streams...</p>
      </div>

      <!-- No Results -->
      <div v-else-if="!filteredItems.length" class="flex flex-col items-center justify-center py-48 gap-6 opacity-30">
         <Film :size="64" />
         <p class="text-[11px] font-black uppercase tracking-widest">No matching titles found</p>
      </div>

      <!-- Item Grid -->
      <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-8 animate-in fade-in slide-in-from-bottom-4 duration-700">
        <div 
          v-for="item in filteredItems" 
          :key="item.id"
          @click="handleAddToDownload(item)"
          class="flex bg-white dark:bg-[#161618] rounded-3xl overflow-hidden group cursor-pointer border border-gray-100 dark:border-white/5 hover:border-purple-500/30 transition-all duration-500 hover:shadow-2xl shadow-purple-500/5 hover:-translate-y-2"
        >
          <!-- Poster -->
          <div class="w-[180px] sm:w-[220px] aspect-[3/4] flex-none relative overflow-hidden">
             <img :src="item.thumbnail" class="w-full h-full object-cover transition-transform duration-1000 group-hover:scale-110" alt="Poster" @error="handleImageError" />
             <div class="absolute inset-0 bg-gradient-to-r from-transparent to-black/10 dark:to-transparent"></div>
          </div>

          <!-- Content -->
          <div class="flex-1 p-6 flex flex-col justify-between">
            <div class="space-y-4">
              <h3 class="text-2xl font-black text-gray-900 dark:text-white group-hover:text-purple-500 transition-colors leading-tight line-clamp-2 uppercase tracking-tight">
                {{ item.title }}
              </h3>
              <p class="text-xs font-medium text-gray-500 dark:text-gray-400 leading-relaxed line-clamp-3 md:line-clamp-4">
                {{ item.description || 'Step into a world of raw emotion and high-stakes drama.' }}
              </p>
            </div>

            <div class="flex items-center justify-between mt-6">
              <!-- Stats -->
              <div class="flex items-center gap-6 text-gray-400 dark:text-gray-500 font-bold text-[10px] tracking-tight">
                <div class="flex items-center gap-2">
                  <Play :size="12" fill="currentColor" />
                  <span>{{ formatStat(item.views) }}</span>
                </div>
                <div class="flex items-center gap-2">
                  <Star :size="12" fill="currentColor" />
                  <span>{{ formatStat(item.likes) }}</span>
                </div>
              </div>

              <!-- Play Button -->
              <button class="bg-gray-100 dark:bg-white text-gray-900 px-8 py-2.5 rounded-xl text-[10px] font-black uppercase flex items-center gap-2 hover:bg-purple-600 hover:text-white transition-all active:scale-95 shadow-sm">
                <Play :size="14" fill="currentColor" /> Play
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Manual Pagination (New) -->
      <div v-if="!loading && (totalPages > 1 || currentPage > 1)" class="mt-20 flex flex-col md:flex-row items-center justify-center gap-10">
        <!-- Pagination Component -->
        <div class="flex items-center gap-3">
          <button 
            @click="goToPage(currentPage - 1)" 
            :disabled="currentPage === 1"
            class="w-12 h-12 bg-white dark:bg-[#161618] rounded-2xl flex items-center justify-center border border-gray-100 dark:border-white/10 text-gray-400 hover:text-purple-500 disabled:opacity-30 disabled:hover:text-gray-400 transition-all shadow-sm"
          >
            <ChevronLeft :size="20" />
          </button>

          <div class="flex items-center gap-2">
            <template v-for="page in displayedPages" :key="page">
              <button 
                v-if="page !== '...'"
                @click="goToPage(page as number)"
                class="min-w-[48px] h-12 px-2 rounded-2xl text-[11px] font-black uppercase transition-all border"
                :class="currentPage === page 
                  ? 'bg-purple-600 text-white border-purple-600 shadow-lg shadow-purple-500/20' 
                  : 'bg-white dark:bg-[#161618] border-gray-100 dark:border-white/10 text-gray-400 hover:text-purple-500 hover:border-purple-500/30'"
              >
                {{ page }}
              </button>
              <span v-else class="text-gray-400 px-2 font-black">...</span>
            </template>
          </div>

          <button 
            @click="goToPage(currentPage + 1)" 
            :disabled="currentPage >= totalPages && totalPages > 0"
            class="w-12 h-12 bg-white dark:bg-[#161618] rounded-2xl flex items-center justify-center border border-gray-100 dark:border-white/10 text-gray-400 hover:text-purple-500 disabled:opacity-30 disabled:hover:text-gray-400 transition-all shadow-sm"
          >
            <ChevronRight :size="20" />
          </button>
        </div>

        <!-- Jump to Page -->
        <div class="flex items-center gap-4 bg-white dark:bg-[#161618] p-2 pl-6 rounded-2xl border border-gray-100 dark:border-white/10 shadow-sm">
           <span class="text-[10px] font-black uppercase text-gray-400 tracking-widest leading-none">Jump to</span>
           <input 
             v-model="jumpPageInput"
             @keyup.enter="handleJumpPage"
             type="number" 
             class="w-16 h-10 bg-gray-50 dark:bg-white/5 border border-transparent focus:border-purple-500/30 rounded-xl px-2 text-center text-xs font-bold outline-none transition-all"
             :placeholder="String(currentPage)"
           />
           <button @click="handleJumpPage" class="bg-purple-600 text-white p-2.5 rounded-xl shadow-lg shadow-purple-500/20 hover:scale-110 active:scale-90 transition-all">
             <ArrowRight :size="16" />
           </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed, onUnmounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { Search, Film, Play, ArrowLeft, Star, ChevronLeft, ChevronRight, ArrowRight } from 'lucide-vue-next';
import { BrowseService, type BrowseItem } from '../services/api/browse.service';
import { useBrowseStore } from '../stores/browseStore';

const route = useRoute();
const router = useRouter();
const browseStore = useBrowseStore();

const categoryName = ref(route.query.name as string || '');
const categoryUrl = ref(route.query.url as string || '');
const service = ref(route.query.service as string || 'ReelShort');

const items = ref<BrowseItem[]>([]);
const totalResults = ref(0);
const loading = ref(true);
const searchQuery = ref('');
const currentPage = ref(1);
const jumpPageInput = ref('');

const totalPages = computed(() => {
  if (!totalResults.value) return 1;
  return Math.ceil(totalResults.value / 20);
});

// UI helper for pagination numbers
const displayedPages = computed(() => {
  const current = currentPage.value;
  const last = totalPages.value;
  const delta = 2;
  const left = current - delta;
  const right = current + delta + 1;
  const range = [];
  const rangeWithDots = [];
  let l;

  for (let i = 1; i <= last; i++) {
    if (i === 1 || i === last || (i >= left && i < right)) {
      range.push(i);
    }
  }

  for (const i of range) {
    if (l) {
      if (i - l === 2) {
        rangeWithDots.push(l + 1);
      } else if (i - l !== 1) {
        rangeWithDots.push('...');
      }
    }
    rangeWithDots.push(i);
    l = i;
  }

  return rangeWithDots;
});

const filteredItems = computed(() => {
  if (!searchQuery.value) return items.value;
  const q = searchQuery.value.toLowerCase();
  return items.value.filter(item => 
    item.title.toLowerCase().includes(q) || 
    (item.description && item.description.toLowerCase().includes(q))
  );
});

const fetchData = async () => {
  if (!categoryUrl.value) return;
  
  loading.value = true;
  try {
    const result = await BrowseService.getShelfList(categoryUrl.value, service.value, currentPage.value);
    items.value = result.items || [];
    totalResults.value = result.total || 0;
  } catch (error) {
    console.error('Failed to fetch category items:', error);
  } finally {
    loading.value = false;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
};

const goToPage = (page: number) => {
  if (page < 1 || (page > totalPages.value && totalPages.value > 0)) return;
  currentPage.value = page;
  fetchData();
};

const handleJumpPage = () => {
  const val = parseInt(jumpPageInput.value);
  if (isNaN(val)) return;
  goToPage(val);
  jumpPageInput.value = '';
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

onMounted(() => {
  fetchData();
});

onUnmounted(() => {
  browseStore.clearActiveShelf();
});
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800;900&display=swap');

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

.animate-in {
  animation: fadeIn 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(30px); }
  to { opacity: 1; transform: translateY(0); }
}

/* Chrome, Safari, Edge, Opera */
input::-webkit-outer-spin-button,
input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

/* Firefox */
input[type=number] {
  -moz-appearance: textfield;
}
</style>
