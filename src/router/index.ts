import { createRouter, createWebHistory } from "vue-router";
import Dashboard from "../pages/Dashboard.vue";
import SoraWatermark from "../pages/SoraWatermark.vue";
import ShortsLibrary from "../pages/ShortsLibrary/index.vue";

const routes = [
  {
    path: "/",
    name: "Dashboard",
    component: Dashboard,
  },
  {
    path: "/sora-watermark",
    name: "SoraWatermark",
    component: SoraWatermark,
  },
  {
    path: "/shorts-library",
    name: "ShortsLibrary",
    component: ShortsLibrary,
  },
  {
    path: "/video-browser",
    name: "VideoBrowser",
    component: () => import("../pages/VideoBrowser.vue"),
  },
  {
    path: "/reelshort",
    name: "ReelShort",
    component: () => import("../pages/ReelShort.vue"),
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

export default router;
