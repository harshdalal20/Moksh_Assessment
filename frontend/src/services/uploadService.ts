import { apiClient } from './api';
import { DrawingUploadResponse, ProcessingJob } from '../types/drawing';

export async function uploadDrawing(
  file: File,
  onProgress?: (percent: number) => void
): Promise<DrawingUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const response = await apiClient.post<DrawingUploadResponse>(
    '/drawings/upload',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (event) => {
        if (!onProgress) {
          return;
        }
        if (event.total && event.total > 0) {
          const percent = Math.min(
            100,
            Math.round((event.loaded * 100) / event.total)
          );
          onProgress(percent);
        }
      },
    }
  );
  return response.data;
}

export async function getDrawingStatus(
  drawingId: string
): Promise<ProcessingJob> {
  const response = await apiClient.get<ProcessingJob>(
    `/drawings/${encodeURIComponent(drawingId)}/status`
  );
  return response.data;
}

export async function getJob(jobId: string): Promise<ProcessingJob> {
  const response = await apiClient.get<ProcessingJob>(
    `/jobs/${encodeURIComponent(jobId)}`
  );
  return response.data;
}

export async function retryJob(jobId: string): Promise<ProcessingJob> {
  const response = await apiClient.post<ProcessingJob>(
    `/jobs/${encodeURIComponent(jobId)}/retry`
  );
  return response.data;
}
