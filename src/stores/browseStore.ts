import { defineStore } from 'pinia';
import type { BrowseItem } from '../services/api/browse.service';

interface BrowseState {
  activeShelf: {
    name: string;
    items: BrowseItem[];
    url?: string;
  } | null;
}

export const useBrowseStore = defineStore('browse', {
  state: (): BrowseState => ({
    activeShelf: null,
  }),
  actions: {
    setActiveShelf(shelf: { name: string; items: BrowseItem[]; url?: string }) {
      this.activeShelf = shelf;
    },
    clearActiveShelf() {
      this.activeShelf = null;
    }
  }
});
