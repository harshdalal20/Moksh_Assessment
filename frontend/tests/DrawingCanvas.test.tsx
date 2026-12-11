import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { DrawingCanvas } from '../src/components/DrawingCanvas';
import { DrawingViewerPage } from '../src/pages/DrawingViewerPage';
import * as datasetService from '../src/services/datasetService';
import * as drawingService from '../src/services/drawingService';
import { DrawingObject } from '../src/types/drawing';

const SAMPLE_OBJECTS: DrawingObject[] = [
  {
    id: 'obj-door-1',
    drawing_id: 'drawing-1',
    class_id: 1,
    original_label: 'single_door',
    current_label: 'single_door',
    category_group: 'doors_windows',
    is_stuff: false,
    display_color: '#E63946',
    annotation_source: 'ground_truth',
    source_sample_id: 'floorplancad_sub_001',
    bbox_x: 0.1,
    bbox_y: 0.2,
    bbox_w: 0.15,
    bbox_h: 0.1,
    pixel_bbox: { x: 100, y: 200, width: 150, height: 100 },
    mask_data: {
      polygons: [
        [
          [0.1, 0.2],
          [0.25, 0.2],
          [0.25, 0.3],
          [0.1, 0.3],
        ],
      ],
    },
    confidence: null,
    is_corrected: false,
    created_at: '2026-12-10T00:00:00Z',
  },
  {
    id: 'obj-wall-1',
    drawing_id: 'drawing-1',
    class_id: 29,
    original_label: 'wall',
    current_label: 'wall',
    category_group: 'structure',
    is_stuff: true,
    display_color: '#1D3557',
    annotation_source: 'ground_truth',
    source_sample_id: 'floorplancad_sub_001',
    bbox_x: 0.0,
    bbox_y: 0.0,
    bbox_w: 0.8,
    bbox_h: 0.05,
    pixel_bbox: { x: 0, y: 0, width: 800, height: 50 },
    mask_data: null,
    confidence: null,
    is_corrected: false,
    created_at: '2026-12-10T00:00:00Z',
  },
];

describe('DrawingCanvas', () => {
  it('renders bounding boxes, segmentation masks, and class labels at pixel coordinates', () => {
    render(
      <DrawingCanvas
        imageUrl="/api/v1/drawings/drawing-1/image"
        imageWidth={1000}
        imageHeight={1000}
        objects={SAMPLE_OBJECTS}
        showBoxes={true}
        showMasks={true}
        showLabels={true}
      />
    );

    const doorGroup = screen.getByTestId('object-overlay-obj-door-1');
    const wallGroup = screen.getByTestId('object-overlay-obj-wall-1');
    expect(doorGroup).toHaveAttribute('data-class-name', 'single_door');
    expect(wallGroup).toHaveAttribute('data-class-name', 'wall');

    // Bounding box <rect> + label pill <rect> inside doorGroup
    const doorRects = doorGroup.querySelectorAll('rect');
    expect(doorRects.length).toBeGreaterThanOrEqual(2);
    expect(doorRects[0]).toHaveAttribute('x', '100');
    expect(doorRects[0]).toHaveAttribute('y', '200');
    expect(doorRects[0]).toHaveAttribute('width', '150');
    expect(doorRects[0]).toHaveAttribute('height', '100');

    // Segmentation mask polygon rendered for door, none for wall
    expect(doorGroup.querySelectorAll('polygon').length).toBe(1);
    expect(wallGroup.querySelectorAll('polygon').length).toBe(0);

    expect(screen.getByText('single_door')).toBeInTheDocument();
    expect(screen.getByText('wall')).toBeInTheDocument();
  });

  it('hides bounding boxes and masks when toggles are disabled', () => {
    render(
      <DrawingCanvas
        imageUrl="/api/v1/drawings/drawing-1/image"
        imageWidth={1000}
        imageHeight={1000}
        objects={SAMPLE_OBJECTS}
        showBoxes={false}
        showMasks={false}
        showLabels={false}
      />
    );

    const doorGroup = screen.getByTestId('object-overlay-obj-door-1');
    expect(doorGroup.querySelectorAll('rect').length).toBe(0);
    expect(doorGroup.querySelectorAll('polygon').length).toBe(0);
    expect(screen.queryByText('single_door')).not.toBeInTheDocument();
  });

  it('calls onSelectObject when an object overlay is clicked and supports zoom controls', () => {
    const onSelect = vi.fn();
    render(
      <DrawingCanvas
        imageUrl="/api/v1/drawings/drawing-1/image"
        imageWidth={1000}
        imageHeight={1000}
        objects={SAMPLE_OBJECTS}
        onSelectObject={onSelect}
      />
    );

    fireEvent.click(screen.getByTestId('object-overlay-obj-door-1'));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(SAMPLE_OBJECTS[0]);

    const resetBtn = screen.getByRole('button', { name: '100%' });
    fireEvent.click(resetBtn);
    expect(screen.getAllByText('100%').length).toBe(2);

    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }));
    expect(screen.getByText('125%')).toBeInTheDocument();
  });
});

describe('DrawingViewerPage class filtering', () => {
  it('filters DrawingCanvas overlays and displays ground-truth badge when a class is toggled', async () => {
    vi.spyOn(drawingService, 'listDrawingObjects').mockResolvedValue({
      drawing_id: 'drawing-1',
      has_ground_truth: true,
      items: SAMPLE_OBJECTS,
    });
    vi.spyOn(drawingService, 'getDrawingObjectCounts').mockResolvedValue({
      drawing_id: 'drawing-1',
      total: 2,
      by_class: [
        {
          class_name: 'single_door',
          category_group: 'doors_windows',
          is_stuff: false,
          display_color: '#E63946',
          count: 1,
        },
        {
          class_name: 'wall',
          category_group: 'structure',
          is_stuff: true,
          display_color: '#1D3557',
          count: 1,
        },
      ],
      by_category_group: [
        { category_group: 'doors_windows', count: 1 },
        { category_group: 'structure', count: 1 },
      ],
    });
    vi.spyOn(drawingService, 'listAnnotationClasses').mockResolvedValue([
      {
        id: 1,
        name: 'single_door',
        category_group: 'doors_windows',
        is_stuff: false,
        display_color: '#E63946',
      },
      {
        id: 29,
        name: 'wall',
        category_group: 'structure',
        is_stuff: true,
        display_color: '#1D3557',
      },
    ]);
    vi.spyOn(datasetService, 'getDatasetSample').mockResolvedValue({
      id: 'sample-uuid-1',
      drawing_id: 'drawing-1',
      sample_id: 'floorplancad_sub_001',
      dataset_name: 'Voxel51/FloorPlanCAD',
      split: 'train',
      filename: 'floorplancad_sub_001.png',
      width: 1000,
      height: 1000,
      channels: 3,
      object_count: 2,
      has_ground_truth: true,
      ingested_at: '2026-12-10T00:00:00Z',
      file_path: 'originals/floorplancad_sub_001.png',
      mime_type: 'image/png',
      source_metadata: {},
    });

    render(
      <MemoryRouter
        initialEntries={['/drawings/drawing-1?sampleId=floorplancad_sub_001']}
      >
        <Routes>
          <Route
            path="/drawings/:drawingId"
            element={<DrawingViewerPage />}
          />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText('FloorPlanCAD Ground Truth')
      ).toBeInTheDocument();
    });

    expect(
      screen.getByTestId('object-overlay-obj-door-1')
    ).toBeInTheDocument();
    expect(
      screen.getByTestId('object-overlay-obj-wall-1')
    ).toBeInTheDocument();

    // Filter by single_door in the ClassFilterSidebar
    const sidebar = screen.getByLabelText('Class filter sidebar');
    const doorFilterBtn = Array.from(sidebar.querySelectorAll('button')).find(
      (btn) => btn.textContent?.includes('single_door')
    );
    expect(doorFilterBtn).toBeDefined();
    fireEvent.click(doorFilterBtn!);

    expect(
      screen.getByTestId('object-overlay-obj-door-1')
    ).toBeInTheDocument();
    expect(
      screen.queryByTestId('object-overlay-obj-wall-1')
    ).not.toBeInTheDocument();
  });
});
