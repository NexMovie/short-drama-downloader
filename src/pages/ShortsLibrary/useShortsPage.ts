// src/pages/ShortsLibrary/useShortsPage.ts
import { ref, watch } from "vue";
import { useSocialLibrary } from "@/composables/useSocialLibrary";
import { useGoogleAccounts } from "@/composables/useGoogleAccounts";
import { useOauthFlow } from "@/composables/useOauthFlow";
import { useSoraStore } from "@/stores/soraStore";
import { storeToRefs } from "pinia";
import { ShortService, type YouTubeShort } from "@/services/api/short.service";
import { SoraService } from "@/services/api/sora.service";

export function useShortsPage() {
  const soraStore = useSoraStore();
  const { channels } = storeToRefs(soraStore);
  
  const { shorts, isLoading, totalRecords, currentPage, fetchShorts, setCategory, deleteShort, categoryType, categoryValue } = useSocialLibrary();
  const { googleAccounts, fetchGoogleAccounts, deleteGoogleAccount } = useGoogleAccounts();
  const { oauthCodeInput, authUrl, openOAuth, submitOAuthCode, fetchOAuthConfig, isAuthorizing } = useOauthFlow();

  const viewMode = ref<"table" | "grid">((localStorage.getItem("library_view_mode") as "table" | "grid") || "table");
  const selectedShort = ref<YouTubeShort | null>(null);
  const showSettings = ref(false);
  const showGoogleAccounts = ref(false);
  const showAddAccountModal = ref(false);
  const isSavingInfo = ref(false);
  
  const channelConfigs = ref<Record<string, string>>({});

  watch(viewMode, (newMode) => {
    localStorage.setItem("library_view_mode", newMode);
  });

  const loadPage = async () => {
    await Promise.all([
      fetchShorts(),
      fetchGoogleAccounts(),
      fetchOAuthConfig(),
    ]);
  };

  const saveEditInfo = async (editForm: any) => {
    if (!selectedShort.value) return;
    isSavingInfo.value = true;
    try {
      const updated = await ShortService.update(selectedShort.value.id, editForm);
      selectedShort.value = { ...selectedShort.value, ...updated };
      await fetchShorts();
    } catch (error) {
      console.error("Failed to save info:", error);
    } finally {
      isSavingInfo.value = false;
    }
  };

  const updatePostStatus = async (short: YouTubeShort) => {
    try {
      await ShortService.update(short.id, { 
        status: short.status,
        published_at: short.published_at 
      });
      alert("Post status updated!");
    } catch (error) {
      console.error("Status update failed:", error);
    }
  };

  const downloadVideo = (short: YouTubeShort) => {
    if (!short.path) return;
    const downloadUrl = `http://127.0.0.1:8000/api/tasks/proxy-file?path=${encodeURIComponent(short.path)}`;
    const filename = short.title?.substring(0, 30) || `short-${short.id}`;
    const url = SoraService.proxyDownload(downloadUrl, `${filename}.mp4`);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${filename}.mp4`;
    link.target = "_blank";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return {
    shorts, isLoading, totalRecords, currentPage, fetchShorts, setCategory, deleteShort,
    categoryType, categoryValue,
    googleAccounts, deleteGoogleAccount, fetchGoogleAccounts,
    oauthCodeInput, authUrl, openOAuth, submitOAuthCode, isAuthorizing,
    viewMode, selectedShort, showSettings, showGoogleAccounts, showAddAccountModal,
    isSavingInfo, channelConfigs, channels,
    loadPage, saveEditInfo, updatePostStatus, downloadVideo,
  };
}
