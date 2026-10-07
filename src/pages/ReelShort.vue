<template>
  <div class="space-y-6">
    <!-- Header -->
    <div
      class="bg-white dark:bg-base-300 rounded-2xl p-6 shadow-sm border border-gray-100 dark:border-base-100"
    >
      <div class="flex items-center gap-3">
        <div
          class="w-10 h-10 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-lg flex items-center justify-center shadow-lg shadow-indigo-500/20"
        >
          <Film :size="20" class="text-white" />
        </div>
        <div>
          <h1 class="text-2xl font-bold text-gray-900 dark:text-base-content">
            ReelShort Downloader
          </h1>
          <p class="text-sm text-gray-600 dark:text-base-content/70">
            Scan and download all episodes from a ReelShort series
          </p>
        </div>
      </div>
    </div>

    <!-- Input Section -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
      <div class="md:col-span-2 space-y-6">
        <div
          class="bg-white dark:bg-base-300 rounded-3xl p-8 shadow-sm border border-gray-100 dark:border-base-100 relative overflow-hidden group"
        >
          <div
            class="absolute top-0 right-0 w-32 h-32 bg-indigo-500/5 rounded-full -mr-16 -mt-16 group-hover:scale-110 transition-transform duration-500"
          ></div>

          <div class="relative space-y-6">
            <div class="space-y-2">
              <label
                class="text-[10px] font-bold text-gray-400 uppercase tracking-widest ml-1"
                >Series URL</label
              >
              <div class="flex gap-3">
                <div class="relative flex-1 group/input">
                  <div
                    class="absolute inset-y-0 left-4 flex items-center text-gray-400 group-focus-within/input:text-indigo-500 transition-colors"
                  >
                    <Link :size="18" />
                  </div>
                  <input
                    v-model="seriesUrl"
                    type="text"
                    placeholder="https://www.reelshort.com/episodes/..."
                    class="w-full pl-12 pr-4 py-4 bg-gray-50 dark:bg-base-200 border-2 border-transparent focus:border-indigo-500 rounded-2xl outline-none transition-all text-sm font-medium"
                  />
                </div>
                <button
                  @click="scanSeries"
                  :disabled="isScanning || !seriesUrl"
                  class="px-8 bg-gray-900 dark:bg-indigo-600 text-white rounded-2xl font-bold text-sm hover:opacity-90 active:scale-95 transition-all disabled:opacity-50 flex items-center gap-2 whitespace-nowrap shadow-lg shadow-indigo-500/20"
                >
                  <Search v-if="!isScanning" :size="18" />
                  <Loader2 v-else :size="18" class="animate-spin" />
                  {{ isScanning ? "SCANNING..." : "SCAN SERIES" }}
                </button>
              </div>
            </div>

            <div
              v-if="scannedInfo"
              class="p-6 bg-indigo-50/50 dark:bg-indigo-900/10 rounded-2xl border border-indigo-100 dark:border-indigo-900/20"
            >
              <div class="flex items-start gap-4">
                <div
                  class="w-24 h-32 bg-gray-200 dark:bg-base-100 rounded-xl overflow-hidden flex-shrink-0 shadow-md relative group/thumb"
                >
                  <img
                    v-if="currentPreviewThumbnail"
                    :src="currentPreviewThumbnail"
                    class="w-full h-full object-cover group-hover/thumb:scale-110 transition-transform duration-500"
                  />
                  <div
                    v-else
                    class="w-full h-full flex items-center justify-center text-indigo-300"
                  >
                    <Film :size="32" />
                  </div>
                </div>
                <div class="flex-1 space-y-2">
                  <h3
                    class="text-lg font-black text-gray-900 dark:text-base-content leading-tight uppercase"
                  >
                    {{ scannedInfo.seriesTitle || "Untitled Series" }}
                  </h3>
                  <div class="flex flex-wrap gap-2 mt-1">
                    <span
                      class="px-3 py-1 bg-white dark:bg-base-100 rounded-full text-[10px] font-bold text-indigo-600 shadow-sm border border-indigo-100 dark:border-indigo-800"
                    >
                      {{ scannedInfo.episodes.length }} EPISODES FOUND
                    </span>
                    <span
                      class="px-3 py-1 bg-white dark:bg-base-100 rounded-full text-[10px] font-bold text-emerald-600 shadow-sm border border-emerald-100 dark:border-emerald-800"
                    >
                      READY TO DOWNLOAD
                    </span>
                  </div>
                  <p class="text-xs text-gray-500 mt-2 line-clamp-2">
                    Successfully extracted stream links for all discovered
                    episodes. You can now start the batch download process.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Episode List -->
        <div
          v-if="scannedInfo && scannedInfo.episodes.length > 0"
          class="bg-white dark:bg-base-300 rounded-3xl shadow-sm border border-gray-100 dark:border-base-100 overflow-hidden"
        >
          <div
            class="p-6 border-b border-gray-100 dark:border-base-100 flex items-center justify-between bg-gray-50/50 dark:bg-base-200/50"
          >
            <h3
              class="text-xs font-black text-gray-900 dark:text-base-content uppercase tracking-widest"
            >
              Episode List
            </h3>
            <div class="flex items-center gap-4">
              <span class="text-[10px] font-bold text-gray-400 uppercase"
                >{{ selectedCount }} selected</span
              >
              <button
                @click="toggleSelectAll"
                class="text-[10px] font-black text-indigo-600 uppercase hover:underline"
              >
                {{ allSelected ? "Deselect All" : "Select All" }}
              </button>
            </div>
          </div>
          <div class="max-h-[500px] overflow-y-auto custom-scrollbar">
            <div
              v-for="ep in scannedInfo.episodes"
              :key="ep.ep_num"
              class="p-4 flex items-center gap-4 hover:bg-gray-50 dark:hover:bg-base-200 transition-colors border-b border-gray-50 dark:border-base-100 last:border-0 group cursor-pointer"
              :class="{
                'bg-indigo-50/50 dark:bg-indigo-900/10':
                  selectedEpisode?.ep_num === ep.ep_num,
              }"
              @click="selectEpisode(ep)"
            >
              <div class="relative">
                <input
                  type="checkbox"
                  :checked="isSelected(ep)"
                  @click.stop="toggleEpisode(ep, $event)"
                  class="w-5 h-5 rounded-lg border-2 border-gray-200 checked:bg-indigo-600 checked:border-indigo-600 transition-all cursor-pointer"
                />
              </div>
              <div
                class="w-12 h-16 rounded-lg bg-gray-100 dark:bg-base-100 overflow-hidden flex-shrink-0 relative"
              >
                <img
                  v-if="ep.thumbnail"
                  :src="ep.thumbnail"
                  class="w-full h-full object-cover"
                />
                <div
                  v-else
                  class="w-full h-full flex items-center justify-center text-[10px] font-black group-hover:bg-indigo-600 group-hover:text-white transition-all text-gray-400"
                >
                  {{ ep.ep_num }}
                </div>
                <div
                  class="absolute bottom-1 right-1 px-1 bg-black/60 rounded text-[8px] text-white font-black"
                >
                  EP {{ ep.ep_num }}
                </div>
              </div>
              <div class="flex-1 min-w-0">
                <p
                  class="text-sm font-bold text-gray-900 dark:text-base-content truncate uppercase"
                >
                  {{ ep.title }}
                </p>
                <p class="text-[10px] text-gray-400 truncate">{{ ep.url }}</p>
              </div>
              <div class="flex items-center gap-2">
                <div
                  v-if="ep.m3u8"
                  class="text-[10px] font-bold text-emerald-500 flex items-center gap-1"
                >
                  <div
                    class="w-1 h-1 bg-emerald-500 rounded-full animate-pulse"
                  ></div>
                  SD STREAM OK
                </div>
                <div v-else class="text-[10px] font-bold text-amber-500">
                  M3U8 MISSING
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Action Sidebar -->
      <div class="space-y-6">
        <div
          class="bg-white dark:bg-base-300 rounded-3xl p-6 shadow-sm border border-gray-100 dark:border-base-100 sticky top-24"
        >
          <h3
            class="text-xs font-black text-gray-900 dark:text-base-content uppercase tracking-widest mb-6 flex items-center gap-2"
          >
            <Settings :size="14" class="text-indigo-500" />
            Download Options
          </h3>

          <div class="space-y-6">
            <div class="space-y-3">
              <label
                class="text-[10px] font-bold text-gray-400 uppercase tracking-widest ml-1"
              >
                Channel Config
              </label>
              <select
                v-model="selectedChannelId"
                :disabled="!!selectedChannelId"
                class="w-full px-4 py-3 bg-gray-50 dark:bg-base-200 rounded-xl text-xs font-medium outline-none focus:ring-1 focus:ring-indigo-500 border border-transparent shadow-inner appearance-none cursor-pointer disabled:opacity-75 disabled:cursor-not-allowed"
              >
                <option :value="null">No Channel (Local Only)</option>
                <option
                  v-for="config in channels"
                  :key="config.id"
                  :value="config.id"
                >
                  {{ config.channel_name }}
                </option>
              </select>
              <p
                v-if="selectedChannelId"
                class="text-[9px] text-gray-400 mt-1 ml-1 italic"
              >
                Locked. Update channel in Shorts Library only.
              </p>
            </div>

            <div class="space-y-4">
              <label class="text-[10px] font-bold text-gray-400 uppercase tracking-widest ml-1">
                Output Location
              </label>
              
              <div class="space-y-3 p-4 bg-gray-50/50 dark:bg-base-200/50 rounded-2xl border border-gray-100 dark:border-base-100">
                <!-- Base Path (Read Only) -->
                <div>
                  <label class="text-[8px] font-black text-gray-400 uppercase ml-1">Base Path</label>
                  <input
                    :value="outputPath"
                    type="text"
                    disabled
                    class="w-full px-3 py-2 bg-white dark:bg-base-100 rounded-lg text-[11px] font-mono text-gray-500 border border-gray-200 dark:border-base-100 mt-1 cursor-not-allowed"
                  />
                </div>

                <!-- Create Movie Folder Toggle -->
                <div class="flex items-center gap-2 py-1">
                  <input
                    id="useMovieName"
                    v-model="useMovieNameDir"
                    type="checkbox"
                    class="w-4 h-4 rounded border-2 border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <label for="useMovieName" class="text-[10px] font-bold text-gray-600 dark:text-gray-400 cursor-pointer uppercase">
                    Create movie folder automatically
                  </label>
                </div>

                <!-- Custom Subfolder -->
                <div>
                  <label class="text-[8px] font-black text-gray-400 uppercase ml-1">Custom Subfolder</label>
                  <input
                    v-model="userCustom"
                    type="text"
                    placeholder="e.g. final_cuts"
                    class="w-full px-3 py-2 bg-white dark:bg-base-100 rounded-lg text-[11px] font-medium border border-gray-200 dark:border-base-100 mt-1 focus:ring-1 focus:ring-indigo-500 outline-none transition-all shadow-sm"
                  />
                </div>

                <!-- Preview -->
                <div class="pt-2 border-t border-gray-100 dark:border-base-100">
                  <span class="text-[8px] font-black text-indigo-500 uppercase ml-1">Full Path Preview:</span>
                  <p class="text-[9px] font-mono text-gray-400 mt-0.5 break-all">
                    {{ finalOutputPath }}
                  </p>
                </div>
              </div>
            </div>

            <div class="space-y-3">
              <label
                class="text-[10px] font-bold text-gray-400 uppercase tracking-widest ml-1"
                >Concurrency</label
              >
              <div class="grid grid-cols-2 gap-2">
                <button
                  v-for="n in [1, 2, 3, 4]"
                  :key="n"
                  @click="concurrency = n"
                  class="py-2.5 rounded-xl text-xs font-bold transition-all border-2"
                  :class="
                    concurrency === n
                      ? 'bg-indigo-600 border-indigo-600 text-white shadow-lg shadow-indigo-500/20'
                      : 'bg-gray-50 dark:bg-base-200 border-transparent text-gray-500'
                  "
                >
                  {{ n }} THREADS
                </button>
              </div>
            </div>

            <div class="pt-4 border-t border-gray-100 dark:border-base-100">
              <button
                @click="startBatchDownload"
                :disabled="!canDownload"
                class="w-full py-4 bg-gradient-to-r from-indigo-600 to-purple-600 text-white rounded-2xl font-black text-sm uppercase tracking-wider shadow-xl shadow-indigo-500/30 hover:shadow-indigo-500/40 active:scale-95 transition-all disabled:opacity-50 disabled:shadow-none mb-3"
              >
                Start {{ selectedCount }} Downloads
              </button>
              <p class="text-[9px] text-gray-400 text-center px-4">
                Videos will be downloaded sequentially using ffmpeg. Keep the
                app open during processing.
              </p>
            </div>
          </div>
        </div>

        <!-- Active Tasks -->
        <div
          v-if="activeTasks.length > 0"
          class="bg-gray-900 rounded-3xl p-6 shadow-xl border border-indigo-500/20 relative overflow-hidden"
        >
          <div class="absolute top-0 left-0 w-full h-1 bg-indigo-500"></div>
          <h3
            class="text-xs font-black text-white uppercase tracking-widest mb-4 flex items-center justify-between"
          >
            Active Downloads
            <span
              class="text-[10px] px-2 py-0.5 bg-indigo-500/20 text-indigo-400 rounded-full border border-indigo-500/30"
              >RUNNING</span
            >
          </h3>
          <div class="space-y-4">
            <div v-for="task in activeTasks" :key="task.id" class="space-y-2">
              <div class="flex items-center justify-between">
                <span
                  class="text-[10px] font-bold text-gray-300 truncate max-w-[150px] uppercase"
                  >{{ task.name }}</span
                >
                <span class="text-[10px] font-mono text-indigo-400"
                  >{{ task.progress }}%</span
                >
              </div>
              <div class="w-full h-1 bg-white/10 rounded-full overflow-hidden">
                <div
                  class="h-full bg-gradient-to-r from-indigo-500 to-purple-500 transition-all duration-300"
                  :style="{ width: task.progress + '%' }"
                ></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Toast -->
    <div
      v-if="showToast"
      class="fixed bottom-8 left-1/2 -translate-x-1/2 px-6 py-3 bg-gray-900 dark:bg-indigo-600 text-white text-xs font-black uppercase tracking-widest rounded-full shadow-2xl z-50 animate-bounce cursor-pointer"
      @click="showToast = false"
    >
      {{ toastMessage }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import { useRoute } from "vue-router";
import { ApiClient } from "@/services/api/client";
import { Film, Link, Search, Loader2, Settings } from "lucide-vue-next";

const route = useRoute();


interface Episode {
  ep_num: number;
  title: string;
  url: string;
  m3u8?: string;
  thumbnail?: string;
}

interface SeriesInfo {
  seriesTitle: string;
  seriesThumbnail?: string;
  episodes: Episode[];
}

interface Task {
  id: number;
  name: string;
  progress: number;
  status: string;
}

const seriesUrl = ref("");
const isScanning = ref(false);
const scannedInfo = ref<SeriesInfo | null>(null);
const selectedEpisodes = ref<Set<number>>(new Set());
const outputPath = ref("./downloads/reelshort");
const concurrency = ref(1);
const activeTasks = ref<Task[]>([]);
const showToast = ref(false);
const toastMessage = ref("");
const selectedEpisode = ref<Episode | null>(null);
const channels = ref<any[]>([]);
const selectedChannelId = ref<number | null>(null);
const userCustom = ref("");
const useMovieNameDir = ref(true);

const currentPreviewThumbnail = computed(() => {
  return selectedEpisode.value?.thumbnail || scannedInfo.value?.seriesThumbnail;
});

const selectedCount = computed(() => selectedEpisodes.value.size);
const allSelected = computed(
  () =>
    scannedInfo.value &&
    selectedEpisodes.value.size === scannedInfo.value.episodes.length,
);
const canDownload = computed(
  () => selectedEpisodes.value.size > 0 && !isScanning.value,
);

const finalOutputPath = computed(() => {
  let path = outputPath.value;
  if (useMovieNameDir.value && scannedInfo.value?.seriesTitle) {
    // Add movies dir if it doesn't end with slash, then add series title
    path = path.replace(/\/$/, ""); 
    path += `/${scannedInfo.value.seriesTitle}`;
  }
  if (userCustom.value) {
    path = path.replace(/\/$/, "");
    path += `/${userCustom.value}`;
  }
  return path;
});

const scanSeries = async () => {
  if (!seriesUrl.value) return;
  isScanning.value = true;
  scannedInfo.value = null;
  selectedEpisodes.value.clear();
  selectedEpisode.value = null;

  try {
    const response = await fetch(`${ApiClient.getBaseUrl()}/api/reelshort/scan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: seriesUrl.value }),
    });

    if (response.ok) {
      const data = await response.json();
      scannedInfo.value = data;
      // Select all by default
      data.episodes.forEach((ep: Episode) =>
        selectedEpisodes.value.add(ep.ep_num),
      );
      if (data.episodes.length > 0) {
        selectedEpisode.value = data.episodes[0];
      }
      toastMessage.value = `Found ${data.episodes.length} episodes!`;
    } else {
      const err = await response.json();
      toastMessage.value = `Scan failed: ${err.detail || "Unknown error"}`;
    }
  } catch (error: any) {
    console.error("Scan error:", error);
    toastMessage.value = `Connection Error: ${error.message || "Check if backend is running"}`;
  } finally {
    isScanning.value = false;
    showToast.value = true;
    setTimeout(() => (showToast.value = false), 3000);
  }
};

const fetchChannels = async () => {
  try {
    const response = await fetch(`${ApiClient.getBaseUrl()}/api/youtube/configs`);
    if (response.ok) {
      channels.value = await response.json();
    }
  } catch (error) {
    console.error("Failed to fetch channels:", error);
  }
};

const fetchSettings = async () => {
  try {
    const response = await fetch(`${ApiClient.getBaseUrl()}/api/settings/`);
    if (response.ok) {
      const data = await response.json();
      if (data.config) {
        if (data.config.selectedChannelId !== undefined) {
          selectedChannelId.value = data.config.selectedChannelId;
        }
        if (data.config.concurrency !== undefined) {
          concurrency.value = data.config.concurrency;
        }
        if (data.config.userCustom !== undefined) {
          userCustom.value = data.config.userCustom;
        }
        if (data.config.useMovieNameDir !== undefined) {
          useMovieNameDir.value = data.config.useMovieNameDir;
        }
      }
    }
  } catch (error) {
    console.error("Failed to fetch settings:", error);
  }
};

const saveSettings = async () => {
  try {
    await fetch(`${ApiClient.getBaseUrl()}/api/settings/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        selectedChannelId: selectedChannelId.value,
        concurrency: concurrency.value,
        userCustom: userCustom.value,
        useMovieNameDir: useMovieNameDir.value,
      }),
    });
  } catch (error) {
    console.error("Failed to save settings:", error);
  }
};

onMounted(async () => {
  await fetchChannels();
  await fetchSettings();
  
  // Handle URL from query params (from Video Browser)
  if (route.query.url) {
    seriesUrl.value = route.query.url as string;
    scanSeries();
  }
});

watch(selectedChannelId, (newId) => {
  if (newId) {
    const channel = channels.value.find((c) => c.id === newId);
    if (channel && channel.output_path) {
      outputPath.value = channel.output_path;
    }
  }
  saveSettings();
});

watch(concurrency, () => {
  saveSettings();
});

watch(userCustom, () => {
  saveSettings();
});

watch(useMovieNameDir, () => {
  saveSettings();
});

const isSelected = (ep: Episode) => selectedEpisodes.value.has(ep.ep_num);

const selectEpisode = (ep: Episode) => {
  selectedEpisode.value = ep;
};

const toggleEpisode = (ep: Episode, event: Event) => {
  event.stopPropagation();
  if (selectedEpisodes.value.has(ep.ep_num)) {
    selectedEpisodes.value.delete(ep.ep_num);
  } else {
    selectedEpisodes.value.add(ep.ep_num);
  }
};

const toggleSelectAll = () => {
  if (!scannedInfo.value) return;
  if (allSelected.value) {
    selectedEpisodes.value.clear();
  } else {
    scannedInfo.value.episodes.forEach((ep) =>
      selectedEpisodes.value.add(ep.ep_num),
    );
  }
};

const startBatchDownload = async () => {
  if (!scannedInfo.value || selectedEpisodes.value.size === 0) return;

  const episodesToDownload = scannedInfo.value.episodes.filter((ep) =>
    selectedEpisodes.value.has(ep.ep_num),
  );

  try {
    const response = await fetch(
      `${ApiClient.getBaseUrl()}/api/reelshort/download`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          seriesTitle: scannedInfo.value.seriesTitle,
          episodes: episodesToDownload,
          outputPath: finalOutputPath.value,
          concurrency: concurrency.value,
          channelConfigId: selectedChannelId.value,
        }),
      },
    );

    if (response.ok) {
      const task = await response.json();
      activeTasks.value.push({
        id: task.id,
        name: scannedInfo.value.seriesTitle,
        progress: 0,
        status: "Running",
      });
      toastMessage.value = "Download task started!";
      // Reset scan info but keep URL
      // scannedInfo.value = null;
    } else {
      const err = await response.json();
      toastMessage.value = `Download failed: ${err.detail || "Unknown error"}`;
    }
  } catch (error) {
    console.error("Download error:", error);
    toastMessage.value = "Failed to connect to backend";
  } finally {
    showToast.value = true;
    setTimeout(() => (showToast.value = false), 3000);
  }
};
</script>

<style scoped>
.custom-scrollbar::-webkit-scrollbar {
  width: 5px;
}
.custom-scrollbar::-webkit-scrollbar-track {
  background: transparent;
}
.custom-scrollbar::-webkit-scrollbar-thumb {
  background: #e5e7eb;
  border-radius: 9999px;
}
.custom-scrollbar::-webkit-scrollbar-thumb:hover {
  background: #d1d5db;
}
:root[data-theme="dark"] .custom-scrollbar::-webkit-scrollbar-thumb {
  background: #1e293b;
}
:root[data-theme="dark"] .custom-scrollbar::-webkit-scrollbar-thumb:hover {
  background: #312e81;
}
</style>
