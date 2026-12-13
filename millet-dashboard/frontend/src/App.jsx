import { Route, Routes } from "react-router-dom";
import { HealthProvider } from "./components/HealthProvider.jsx";
import Overview from "./pages/Overview.jsx";
import Batches from "./pages/Batches.jsx";
import BatchDetail from "./pages/BatchDetail.jsx";
import Validation from "./pages/Validation.jsx";
import Quality from "./pages/Quality.jsx";
import Ledger from "./pages/Ledger.jsx";
import NotFound from "./pages/NotFound.jsx";
import Demo from "./pages/Demo.jsx";

export default function App() {
  return (
    <HealthProvider>
      <Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/demo" element={<Demo />} />
        <Route path="/batches" element={<Batches />} />
        <Route path="/batches/:batchId" element={<BatchDetail />} />
        <Route path="/validation" element={<Validation />} />
        <Route path="/quality" element={<Quality />} />
        <Route path="/ledger" element={<Ledger />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </HealthProvider>
  );
}
