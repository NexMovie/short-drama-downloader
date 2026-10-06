// src/services/api/short.service.ts
import { ApiClient } from './client'

export interface YouTubeShort {
  id: string | number; // dl_ prefix for raw downloads
  platform: string;
  title: string;
  description: string;
  tags: string;
  status: string;
  channel_name: string;
  path: string;
  link: string;
  video_provider: string;
  created_at: string;
  download_video_id?: number;
  scheduled_at?: string;
  published_at?: string;
}

export interface SocialResponse {
  total: number;
  page: number;
  page_size: number;
  data: YouTubeShort[];
}

export class ShortService {
  private static readonly BASE_URL = '/api/social/contents'

  static async list(params: { category_type?: string; category_value?: string; page?: number; page_size?: number }): Promise<SocialResponse> {
    const query = new URLSearchParams()
    
    if (params.category_type === 'platform' && params.category_value) {
      query.append("platform", params.category_value.toUpperCase())
    } else if (params.category_type === 'provider' && params.category_value) {
      query.append("provider", params.category_value.toLowerCase())
    }
    
    if (params.page) query.append("page", params.page.toString())
    if (params.page_size) query.append("page_size", params.page_size.toString())

    const url = query.toString() ? `${this.BASE_URL}?${query.toString()}` : this.BASE_URL
    return ApiClient.get<SocialResponse>(url)
  }

  static async update(id: string | number, data: any): Promise<YouTubeShort> {
    return ApiClient.patch<YouTubeShort>(`${this.BASE_URL}/${id}`, data)
  }

  static async delete(id: string | number): Promise<void> {
    return ApiClient.delete(`${this.BASE_URL}/${id}`)
  }

  static getVideoUrl(path: string): string {
    if (!path) return "";
    const baseUrl = ApiClient.getBaseUrl() || "http://127.0.0.1:8000";
    return `${baseUrl}/api/download-video?path=${encodeURIComponent(path)}`;
  }
}
