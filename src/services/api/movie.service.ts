// src/services/api/movie.service.ts
import { ApiClient } from "./client";

export interface EpisodeItem {
  episode_number: number;
  title: string;
  stream_url?: string | null;
  thumbnail?: string | null;
  duration?: number | null;
  quality?: string | null;
}

export interface MovieContentResponse {
  platform: string;
  title: string;
  slug?: string | null;
  description?: string | null;
  poster?: string | null;
  total_episodes: number;
  source_url: string;
  episodes: EpisodeItem[];
}

export interface MovieListItem {
  id: string;
  title: string;
  slug?: string | null;
  platform: string;
  thumbnail?: string | null;
  episodes_count?: number;
  description?: string;
  genres: string[];
  url: string;
  views?: string | null;
  likes?: string | null;
  is_trending?: boolean;
}

export interface MovieListResponse {
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  genre?: string | null;
  platform?: string | null;
  items: MovieListItem[];
}

export interface GenreItem {
  name: string;
  slug: string;
  count: number;
  platforms: string[];
}

export interface GenreListResponse {
  total: number;
  genres: GenreItem[];
}

export interface TrendingResponse {
  total: number;
  platform?: string | null;
  items: MovieListItem[];
}

export interface PlatformInfo {
  id: string;
  name: string;
  example_url: string;
}

export class MovieService {
  /**
   * Fetch full movie/drama content with episodes and streaming URLs (GET)
   */
  public static async getContent(url: string): Promise<MovieContentResponse> {
    return ApiClient.get<MovieContentResponse>(`/api/v1/movie/content?url=${encodeURIComponent(url)}`);
  }

  /**
   * Fetch full movie/drama content with episodes and streaming URLs (POST)
   */
  public static async getContentPost(url: string): Promise<MovieContentResponse> {
    return ApiClient.post<MovieContentResponse>("/api/v1/movie/content", { url });
  }

  /**
   * Get trending dramas across platforms
   */
  public static async getTrending(limit: number = 15, platform?: string): Promise<TrendingResponse> {
    const pParam = platform ? `&platform=${platform}` : "";
    return ApiClient.get<TrendingResponse>(`/api/v1/movie/trending?limit=${limit}${pParam}`);
  }

  /**
   * Get paginated drama movies with filters
   */
  public static async getListing(params: {
    page?: number;
    limit?: number;
    genre?: string;
    platform?: string;
    search?: string;
  } = {}): Promise<MovieListResponse> {
    const query = new URLSearchParams();
    if (params.page) query.append("page", params.page.toString());
    if (params.limit) query.append("limit", params.limit.toString());
    if (params.genre) query.append("genre", params.genre);
    if (params.platform) query.append("platform", params.platform);
    if (params.search) query.append("search", params.search);

    return ApiClient.get<MovieListResponse>(`/api/v1/movie/list?${query.toString()}`);
  }

  /**
   * List available drama genres with counts
   */
  public static async getGenres(platform?: string): Promise<GenreListResponse> {
    const pParam = platform ? `?platform=${platform}` : "";
    return ApiClient.get<GenreListResponse>(`/api/v1/movie/genres${pParam}`);
  }

  /**
   * Shortcut to get movies by specific genre
   */
  public static async getByGenre(genreSlug: string, page: number = 1, limit: number = 20): Promise<MovieListResponse> {
    return ApiClient.get<MovieListResponse>(`/api/v1/movie/genres/${encodeURIComponent(genreSlug)}?page=${page}&limit=${limit}`);
  }

  /**
   * Get supported platforms
   */
  public static async getSupportedPlatforms(): Promise<PlatformInfo[]> {
    return ApiClient.get<PlatformInfo[]>("/api/v1/movie/supported-platforms");
  }

  /**
   * Detect platform for a given URL
   */
  public static async detectPlatform(url: string): Promise<{ url: string; platform: string; supported: boolean }> {
    return ApiClient.get<{ url: string; platform: string; supported: boolean }>(
      `/api/v1/movie/detect?url=${encodeURIComponent(url)}`
    );
  }
}
