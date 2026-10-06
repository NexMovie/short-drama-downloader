<template>
  <div class="max-w-4xl mx-auto space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
    <!-- Header -->
    <div class="flex items-center gap-6">
      <div class="w-14 h-14 bg-gradient-to-br from-blue-500 to-purple-600 rounded-2xl flex items-center justify-center shadow-xl shadow-blue-500/10">
        <SettingsIcon :size="28" class="text-white" />
      </div>
      <div>
        <h1 class="text-3xl font-black tracking-tight text-gray-900 dark:text-white uppercase">System Settings</h1>
        <p class="text-[10px] font-bold text-gray-400 uppercase tracking-[0.2em] mt-1">Configure your performance & experience preferences</p>
      </div>
    </div>

    <!-- Settings Sections -->
    <div class="grid grid-cols-1 gap-6">
      <!-- Performance Section -->
      <div class="bg-white dark:bg-[#161618] rounded-[2.5rem] border border-gray-100 dark:border-white/5 shadow-sm p-10 overflow-hidden relative">
        <div class="flex items-start justify-between relative z-10">
          <div class="space-y-4">
            <div class="flex items-center gap-3">
               <Zap :size="20" class="text-purple-500" />
               <h2 class="text-xl font-black text-gray-900 dark:text-white uppercase tracking-tight">Browse Optimization</h2>
            </div>
            <p class="text-sm text-gray-500 dark:text-gray-400 max-w-md leading-relaxed">Control how the Video Browser caches information. Disabling cache will ensure you always see live data but may increase load times.</p>
          </div>
          
          <div class="flex items-center gap-4">
            <span class="text-[10px] font-black uppercase text-gray-400 tracking-widest">{{ config.browse_cache_enabled ? 'Active' : 'Disabled' }}</span>
            <button 
              @click="toggleCache" 
              class="w-16 h-8 rounded-full p-1 transition-all duration-300 relative"
              :class="config.browse_cache_enabled ? 'bg-purple-600' : 'bg-gray-200 dark:bg-white/10'"
            >
               <div 
                 class="w-6 h-6 bg-white rounded-full shadow-lg transition-all duration-300 transform"
                 :class="config.browse_cache_enabled ? 'translate-x-8' : 'translate-x-0'"
               />
            </button>
          </div>
        </div>

        <div v-if="config.browse_cache_enabled" class="mt-10 pt-8 border-t border-gray-100 dark:border-white/5 space-y-6 animate-in slide-in-from-top-2 duration-300">
           <div class="flex flex-col md:flex-row md:items-center justify-between gap-6">
              <div class="space-y-1">
                 <h4 class="text-xs font-bold text-gray-700 dark:text-gray-300 uppercase tracking-wider">Cache TTL (Seconds)</h4>
                 <p class="text-[10px] text-gray-400 font-medium italic">Defaults to 300 seconds (5 minutes)</p>
              </div>
              <input 
                v-model.number="config.browse_cache_duration"
                type="number" 
                class="w-32 bg-gray-50 dark:bg-white/5 border border-transparent focus:border-purple-500/30 rounded-xl px-4 py-2.5 text-center text-sm font-bold outline-none transition-all shadow-inner"
              />
           </div>
        </div>

        <div class="absolute top-0 right-0 p-8 opacity-5 pointer-events-none">
           <Zap :size="120" />
        </div>
      </div>

      <!-- Action Footer -->
      <div class="flex items-center justify-end gap-4 p-4">
        <button 
          @click="saveSettings"
          :disabled="saving"
          class="bg-gray-900 dark:bg-white text-white dark:text-gray-900 px-10 py-4 rounded-2xl text-[10px] font-black uppercase tracking-[0.2em] shadow-2xl transition-all active:scale-95 disabled:opacity-50 flex items-center gap-3"
        >
           <Save :size="16" />
           {{ saving ? 'Persisting...' : 'Save Configuration' }}
        </button>
      </div>
    </div>

    <!-- Success Toast (Simplified) -->
    <div v-if="showToast" class="fixed bottom-12 right-12 bg-green-500 text-white px-8 py-4 rounded-[1.5rem] shadow-[0_20px_40px_-10px_rgba(34,197,94,0.3)] animate-in slide-in-from-right-10 flex items-center gap-4 z-50">
       <CheckCircle2 :size="20" />
       <span class="text-[11px] font-black uppercase tracking-widest">Preferences Saved</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { Settings as SettingsIcon, Zap, Save, CheckCircle2 } from 'lucide-vue-next';
import { SettingsService } from '../services/api/settings.service';

const config = ref({
  browse_cache_enabled: true,
  browse_cache_duration: 300
});

const loading = ref(true);
const saving = ref(false);
const showToast = ref(false);

const fetchData = async () => {
  try {
    const settings = await SettingsService.getSettings();
    if (settings.config) {
      config.value = {
        ...config.value,
        ...settings.config
      };
    }
  } catch (error) {
    console.error('Failed to fetch settings:', error);
  } finally {
    loading.value = false;
  }
};

const toggleCache = () => {
  config.value.browse_cache_enabled = !config.value.browse_cache_enabled;
};

const saveSettings = async () => {
  saving.value = true;
  try {
    await SettingsService.updateSettings(config.value);
    showToast.value = true;
    setTimeout(() => {
      showToast.value = false;
    }, 3000);
  } catch (error) {
    console.error('Failed to save settings:', error);
    alert('Failed to save settings');
  } finally {
    saving.value = false;
  }
};

onMounted(() => {
  fetchData();
});
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800;900&display=swap');

.font-sans {
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
}

.animate-in {
  animation: fadeIn 0.6s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}

/* Remove spin buttons from number input */
input::-webkit-outer-spin-button,
input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}
input[type=number] {
  -moz-appearance: textfield;
}
</style>
