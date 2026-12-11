import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from './components/AppLayout';
import { CorrectionsPage } from './pages/CorrectionsPage';
import { DatasetBrowserPage } from './pages/DatasetBrowserPage';
import { DrawingViewerPage } from './pages/DrawingViewerPage';
import { ObjectAnalysisPage } from './pages/ObjectAnalysisPage';
import { RevisionComparisonPage } from './pages/RevisionComparisonPage';
import { SupplementaryPage } from './pages/SupplementaryPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Navigate to="/dataset" replace />} />
          <Route path="/dataset" element={<DatasetBrowserPage />} />
          <Route path="/drawings/:drawingId" element={<DrawingViewerPage />} />
          <Route
            path="/drawings/:drawingId/analysis"
            element={<ObjectAnalysisPage />}
          />
          <Route path="/upload" element={<Navigate to="/dataset" replace />} />
          <Route path="/revisions" element={<RevisionComparisonPage />} />
          <Route path="/corrections" element={<CorrectionsPage />} />
          <Route path="/supplementary" element={<SupplementaryPage />} />
          <Route path="*" element={<Navigate to="/dataset" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
