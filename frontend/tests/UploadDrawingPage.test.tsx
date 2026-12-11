import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { UploadDrawingPage } from '../src/pages/UploadDrawingPage';
import * as drawingService from '../src/services/drawingService';
import * as uploadService from '../src/services/uploadService';

describe('UploadDrawingPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(drawingService, 'listDrawings').mockResolvedValue({
      items: [],
      total: 0,
    });
  });

  it('displays a validation error banner when an unsupported file is selected', async () => {
    render(
      <MemoryRouter>
        <UploadDrawingPage />
      </MemoryRouter>
    );

    const input = screen.getByTestId('drawing-file-input') as HTMLInputElement;
    const invalidFile = new File(['hello'], 'notes.txt', {
      type: 'text/plain',
    });

    fireEvent.change(input, { target: { files: [invalidFile] } });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Unsupported file "notes.txt"/i)
    ).toBeInTheDocument();
  });

  it('displays server error banner when upload fails and completed tracker when upload succeeds', async () => {
    const uploadSpy = vi
      .spyOn(uploadService, 'uploadDrawing')
      .mockRejectedValueOnce(new Error('File is not a valid readable image.'))
      .mockResolvedValueOnce({
        drawing: {
          id: 'upload-drawing-1',
          filename: 'plan_v1.png',
          source_type: 'user_upload',
          mime_type: 'image/png',
          width: 800,
          height: 600,
          channels: 3,
          has_ground_truth: false,
          processing_status: 'completed',
          file_path: 'originals/abc_plan_v1.png',
          created_at: '2026-12-10T00:00:00Z',
        },
        job: {
          id: 'job-1',
          job_type: 'drawing_upload',
          target_id: 'upload-drawing-1',
          status: 'completed',
          error_message: null,
          logs: [
            {
              timestamp: '2026-12-10T00:00:00Z',
              level: 'INFO',
              message: 'Saved original drawing (800x600, 3ch).',
            },
          ],
          retry_count: 0,
          created_at: '2026-12-10T00:00:00Z',
          updated_at: '2026-12-10T00:00:00Z',
        },
      });

    render(
      <MemoryRouter>
        <UploadDrawingPage />
      </MemoryRouter>
    );

    const input = screen.getByTestId('drawing-file-input') as HTMLInputElement;
    const pngFile = new File([new Uint8Array([137, 80, 78, 71])], 'plan_v1.png', {
      type: 'image/png',
    });

    // First attempt: server rejects corrupt file
    fireEvent.change(input, { target: { files: [pngFile] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload Drawing' }));

    await waitFor(() => {
      expect(
        screen.getByText('File is not a valid readable image.')
      ).toBeInTheDocument();
    });

    // Second attempt: valid upload succeeds
    fireEvent.change(input, { target: { files: [pngFile] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload Drawing' }));

    await waitFor(() => {
      expect(
        screen.getByLabelText('Processing job status')
      ).toBeInTheDocument();
    });

    expect(uploadSpy).toHaveBeenCalledTimes(2);
    expect(screen.getByText('plan_v1.png')).toBeInTheDocument();
    expect(screen.getByText('Unannotated User Upload')).toBeInTheDocument();
    expect(screen.getByText(/800 × 600 px/)).toBeInTheDocument();

    const viewerLink = screen.getByRole('link', { name: 'Open in Viewer' });
    expect(viewerLink).toHaveAttribute('href', '/drawings/upload-drawing-1');
  });
});
