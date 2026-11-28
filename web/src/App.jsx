import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./api.js";
import { useLang } from "./i18n.jsx";
import Login from "./pages/Login.jsx";
import CitizenHome from "./pages/citizen/Home.jsx";
import Report from "./pages/citizen/Report.jsx";
import ComplaintDetail from "./pages/citizen/ComplaintDetail.jsx";
import Profile from "./pages/citizen/Profile.jsx";
import StaffLayout from "./pages/staff/Layout.jsx";
import Dashboard from "./pages/staff/Dashboard.jsx";
import Videos from "./pages/staff/Videos.jsx";
import Review from "./pages/staff/Review.jsx";
import Complaints from "./pages/staff/Complaints.jsx";
import Reinspect from "./pages/staff/Reinspect.jsx";
import Analytics from "./pages/staff/Analytics.jsx";
import Public from "./pages/Public.jsx";

const homeFor = (u) => (u.role === "citizen" ? "/c" : u.role === "contractor" ? "/s/complaints" : "/s");

function Guard({ roles, children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeFor(user)} replace />;
  return children;
}

export default function App() {
  const { user } = useAuth();
  const { t } = useLang();
  if (user === undefined) return <p className="muted" style={{ padding: 24 }}>{t("loading")}</p>;
  const officials = ["engineer", "senior", "admin"];
  return (
    <Routes>
      <Route path="/public" element={<Public />} />
      <Route path="/login" element={user ? <Navigate to={homeFor(user)} replace /> : <Login />} />
      <Route path="/c" element={<Guard roles={["citizen"]}><CitizenHome /></Guard>} />
      <Route path="/c/report" element={<Guard roles={["citizen"]}><Report /></Guard>} />
      <Route path="/c/profile" element={<Guard roles={["citizen"]}><Profile /></Guard>} />
      <Route path="/c/complaint/:id" element={<Guard roles={["citizen"]}><ComplaintDetail /></Guard>} />
      <Route path="/s" element={<Guard roles={[...officials, "contractor"]}><StaffLayout /></Guard>}>
        <Route index element={<Guard roles={officials}><Dashboard /></Guard>} />
        <Route path="videos" element={<Guard roles={officials}><Videos /></Guard>} />
        <Route path="review" element={<Guard roles={officials}><Review /></Guard>} />
        <Route path="complaints" element={<Complaints />} />
        <Route path="reinspect" element={<Guard roles={officials}><Reinspect /></Guard>} />
        <Route path="analytics" element={<Guard roles={officials}><Analytics /></Guard>} />
      </Route>
      <Route path="*" element={<Navigate to={user ? homeFor(user) : "/login"} replace />} />
    </Routes>
  );
}
