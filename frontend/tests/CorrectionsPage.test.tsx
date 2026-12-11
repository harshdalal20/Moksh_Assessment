import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AnnotationEditForm } from '../src/components/AnnotationEditForm';
import { CorrectionsPage } from '../src/pages/CorrectionsPage';
import * as correctionService from '../src/services/correctionService';
import { AnnotationClass, DrawingObject } from '../src/types/drawing';

const TEST_CLASSES: AnnotationClass[] = [
  {
    id: 1,
    name: 'chair',
    category_group: 'furniture',
    is_stuff: false,
    display_color: '#E63946',
  },
  {
    id: 2,
    name: 'sofa',
    category_group: 'furniture',
    is_stuff: false,
    display_color: '#457B9D',
  },
];

const TEST_OBJECT: DrawingObject = {
  id: 'obj-1',
  drawing_id: 'draw-1',
  class_id: 1,
  original_label: 'chair',
  current_label: 'chair',
  category_group: 'furniture',
  is_stuff: false,
  display_color: '#E63946',
  annotation_source: 'ground_truth',
  source_sample_id: 'floorplancad_sub_001',
  bbox_x: 0.2,
  bbox_y: 0.3,
  bbox_w: 0.05,
  bbox_h: 0.05,
  pixel_bbox: { x: 200, y: 240, width: 50, height: 40 },
  mask_data: null,
  confidence: null,
  is_corrected: false,
  created_at: '2026-12-10T00:00:00Z',
};

describe('CorrectionsPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('shows empty state when no corrections exist', async () => {
    vi.spyOn(correctionService, 'listAllCorrections').mockResolvedValue({
      items: [],
      total: 0,
    });

    render(
      <MemoryRouter>
        <CorrectionsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText('No annotation corrections recorded yet')
      ).toBeInTheDocument();
    });
  });

  it('renders audit table with original vs corrected values and user identity', async () => {
    vi.spyOn(correctionService, 'listAllCorrections').mockResolvedValue({
      items: [
        {
          id: 'corr-1',
          object_id: 'obj-1',
          drawing_id: 'draw-1',
          original_value: { label: 'chair' },
          corrected_value: { label: 'sofa' },
          user_identity: 'local-engineer',
          notes: 'Armchair relabeled to sofa',
          created_at: '2026-12-10T10:00:00Z',
        },
      ],
      total: 1,
    });

    render(
      <MemoryRouter>
        <CorrectionsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Audit Records (1)')).toBeInTheDocument();
    });

    expect(screen.getByText('chair')).toBeInTheDocument();
    expect(screen.getByText('sofa')).toBeInTheDocument();
    expect(screen.getByText('local-engineer')).toBeInTheDocument();
    expect(screen.getByText('Armchair relabeled to sofa')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Drawing' })).toHaveAttribute(
      'href',
      '/drawings/draw-1'
    );
  });
});

describe('AnnotationEditForm', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('submits correction and invokes onCorrected while preserving original_label', async () => {
    const updatedObject: DrawingObject = {
      ...TEST_OBJECT,
      class_id: 2,
      current_label: 'sofa',
      is_corrected: true,
    };
    const record = {
      id: 'corr-2',
      object_id: 'obj-1',
      drawing_id: 'draw-1',
      original_value: { label: 'chair' },
      corrected_value: { label: 'sofa' },
      user_identity: 'local-engineer',
      notes: 'Verified in viewer',
      created_at: '2026-12-10T12:00:00Z',
    };

    const createSpy = vi
      .spyOn(correctionService, 'createObjectCorrection')
      .mockResolvedValue({ object: updatedObject, correction: record });
    const onCorrected = vi.fn();

    render(
      <AnnotationEditForm
        object={TEST_OBJECT}
        classes={TEST_CLASSES}
        onCorrected={onCorrected}
      />
    );

    fireEvent.change(screen.getByLabelText('New Class Label'), {
      target: { value: 'sofa' },
    });
    fireEvent.change(screen.getByLabelText('Notes (optional)'), {
      target: { value: 'Verified in viewer' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save Correction' }));

    await waitFor(() => {
      expect(onCorrected).toHaveBeenCalledWith(updatedObject, record);
    });

    expect(createSpy).toHaveBeenCalledWith('obj-1', {
      corrected_label: 'sofa',
      user_identity: 'local-engineer',
      notes: 'Verified in viewer',
    });
    expect(
      screen.getByText(/original "chair" preserved/i)
    ).toBeInTheDocument();
  });
});
