import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "sonner";
import { Header } from "@/components/aros/Header";
import Playground from "@/pages/Playground";
import Plugins from "@/pages/Plugins";
import Scale from "@/pages/Scale";
import Runs from "@/pages/Runs";
import Cluster from "@/pages/Cluster";

function App() {
  return (
    <div className="min-h-screen bg-[#090A0F] text-slate-100">
      <BrowserRouter>
        <Header />
        <Routes>
          <Route path="/" element={<Playground />} />
          <Route path="/plugins" element={<Plugins />} />
          <Route path="/scale" element={<Scale />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/cluster" element={<Cluster />} />
        </Routes>
      </BrowserRouter>
      <Toaster theme="dark" position="bottom-right" toastOptions={{ style: { background: "#171A26", border: "1px solid #232738", color: "#F1F5F9" } }} />
    </div>
  );
}

export default App;
