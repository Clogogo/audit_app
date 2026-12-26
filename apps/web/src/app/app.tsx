import { lazy, Suspense, useEffect } from 'react';
import { BrowserRouter, Navigate, Routes, Route, useLocation } from 'react-router-dom';
import { NotificationProvider } from '../hooks';
import { AuthProvider } from '../contexts/AuthContext';
import { ProtectedRoute } from '../components/ProtectedRoute';
import { PermissionRoute } from '../components/PermissionRoute';
import { PlatformAdminRoute } from '../components/PlatformAdminRoute';
import { HomeRoute } from '../components/HomeRoute';
import { Layout } from '../components/Layout';
import { LoadingScreen } from '../components/LoadingScreen';
import { AppDialogs, dismissConfirmations } from '../components/AppDialogs';
import { Login } from '../pages/Login';
import { Register } from '../pages/Register';
import { ForgotPassword } from '../pages/ForgotPassword';
import { ResetPassword } from '../pages/ResetPassword';
import { VerifyEmail } from '../pages/VerifyEmail';
import { CheckEmail } from '../pages/CheckEmail';

// Everything behind sign-in loads when first visited, to keep the first download small.
const Transactions = lazy(() => import('../pages/Transactions').then(m => ({ default: m.Transactions })));
const Upload = lazy(() => import('../pages/Upload').then(m => ({ default: m.Upload })));
const Reconciliation = lazy(() => import('../pages/Reconciliation').then(m => ({ default: m.Reconciliation })));
const AuditLog = lazy(() => import('../pages/AuditLog').then(m => ({ default: m.AuditLog })));
const Reports = lazy(() => import('../pages/Reports').then(m => ({ default: m.Reports })));
const Banks = lazy(() => import('../pages/Banks').then(m => ({ default: m.Banks })));
const BankAccountReports = lazy(() => import('../pages/BankAccountReports'));
const Tax = lazy(() => import('../pages/Tax').then(m => ({ default: m.Tax })));
const FinancialStatements = lazy(() => import('../pages/FinancialStatements').then(m => ({ default: m.FinancialStatements })));
const Assets = lazy(() => import('../pages/Assets').then(m => ({ default: m.Assets })));
const TaxCalendar = lazy(() => import('../pages/TaxCalendar').then(m => ({ default: m.TaxCalendar })));
const StaffLoans = lazy(() => import('../pages/StaffLoans').then(m => ({ default: m.StaffLoans })));
const AdvancePayments = lazy(() => import('../pages/AdvancePayments').then(m => ({ default: m.AdvancePayments })));
const TeacherBonuses = lazy(() => import('../pages/TeacherBonuses').then(m => ({ default: m.TeacherBonuses })));
const StaffDirectory = lazy(() => import('../pages/StaffDirectory').then(m => ({ default: m.StaffDirectory })));
const ClassDetail = lazy(() => import('../pages/ClassDetail').then(m => ({ default: m.ClassDetail })));
const Classes = lazy(() => import('../pages/Classes').then(m => ({ default: m.Classes })));
const Families = lazy(() => import('../pages/Families').then(m => ({ default: m.Families })));
const FamilyDetail = lazy(() => import('../pages/FamilyDetail').then(m => ({ default: m.FamilyDetail })));
const PaymentChecklist = lazy(() => import('../pages/PaymentChecklist').then(m => ({ default: m.PaymentChecklist })));
const Students = lazy(() => import('../pages/Students').then(m => ({ default: m.Students })));
const Payments = lazy(() => import('../pages/Payments').then(m => ({ default: m.Payments })));
const Payroll = lazy(() => import('../pages/Payroll').then(m => ({ default: m.Payroll })));
const ChartOfAccounts = lazy(() => import('../pages/ChartOfAccounts').then(m => ({ default: m.ChartOfAccounts })));
const AccountingReports = lazy(() => import('../pages/AccountingReports').then(m => ({ default: m.AccountingReports })));
const FinancialReports = lazy(() => import('../pages/FinancialReports').then(m => ({ default: m.FinancialReports })));
const FinancialReport = lazy(() => import('../pages/FinancialReport').then(m => ({ default: m.FinancialReport })));
const Terms = lazy(() => import('../pages/Terms').then(m => ({ default: m.Terms })));
const SchoolLoans = lazy(() => import('../pages/SchoolLoans').then(m => ({ default: m.SchoolLoans })));
const UserManagement = lazy(() => import('../pages/UserManagement').then(m => ({ default: m.UserManagement })));
const RoleManagement = lazy(() => import('../pages/RoleManagement').then(m => ({ default: m.RoleManagement })));
const InventoryItems = lazy(() => import('../pages/InventoryItems').then(m => ({ default: m.InventoryItems })));
const StockRequests = lazy(() => import('../pages/StockRequests').then(m => ({ default: m.StockRequests })));
const StockMovements = lazy(() => import('../pages/StockMovements').then(m => ({ default: m.StockMovements })));
const InventoryReport = lazy(() => import('../pages/InventoryReport').then(m => ({ default: m.InventoryReport })));
const SchoolProfile = lazy(() => import('../pages/SchoolProfile').then(m => ({ default: m.SchoolProfile })));
const Settings = lazy(() => import('../pages/Settings').then(m => ({ default: m.Settings })));
const SchoolCalendar = lazy(() => import('../pages/SchoolCalendar').then(m => ({ default: m.SchoolCalendar })));
const SystemLog = lazy(() => import('../pages/SystemLog').then(m => ({ default: m.SystemLog })));
const SchoolRequests = lazy(() => import('../pages/SchoolRequests').then(m => ({ default: m.SchoolRequests })));
const SchoolDecisions = lazy(() => import('../pages/SchoolDecisions').then(m => ({ default: m.SchoolDecisions })));
const Library = lazy(() => import('../pages/Library').then(m => ({ default: m.Library })));

function DismissConfirmationsOnNavigate() {
  const { pathname } = useLocation();
  useEffect(dismissConfirmations, [pathname]);
  return null;
}

export function App() {
  return (
    <NotificationProvider>
      <AppDialogs />
      <AuthProvider>
        <BrowserRouter>
          <DismissConfirmationsOnNavigate />
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            <Route path="/check-email" element={<CheckEmail />} />

            {/* "/" shows the Landing page signed-out, or the Dashboard
                (any active logged-in user, regardless of role) signed-in. */}
            <Route path="/" element={<HomeRoute />} />

            {/* Protected routes */}
            <Route
              path="/*"
              element={
                <ProtectedRoute>
                  <Layout>
                    <Suspense fallback={<LoadingScreen />}>
                      <Routes>
                        <Route path="/school-calendar" element={<SchoolCalendar />} />
                        <Route path="/transactions" element={<PermissionRoute permission="transactions"><Transactions /></PermissionRoute>} />
                        <Route path="/upload" element={<PermissionRoute permission="banking"><Upload /></PermissionRoute>} />
                        <Route path="/reconciliation" element={<PermissionRoute permission="banking"><Reconciliation /></PermissionRoute>} />
                        <Route path="/audit-log" element={<PermissionRoute permission="audit_log"><AuditLog /></PermissionRoute>} />
                        <Route path="/reports" element={<PermissionRoute permission="banking"><Reports /></PermissionRoute>} />
                        <Route path="/bank-reports" element={<PermissionRoute permission="banking"><BankAccountReports /></PermissionRoute>} />
                        <Route path="/banks" element={<PermissionRoute permission="banking"><Banks /></PermissionRoute>} />
                        <Route path="/financial-reports" element={<PermissionRoute permission="tax"><FinancialReports /></PermissionRoute>} />
                        <Route path="/financial-reports/:slug" element={<PermissionRoute permission="tax"><FinancialReport /></PermissionRoute>} />
                        <Route path="/tax" element={<PermissionRoute permission="tax"><Tax /></PermissionRoute>} />
                        <Route path="/tax/chart-of-accounts" element={<PermissionRoute permission="tax"><ChartOfAccounts /></PermissionRoute>} />
                        <Route path="/tax/accounting-reports" element={<PermissionRoute permission="tax"><AccountingReports /></PermissionRoute>} />
                        <Route path="/tax/financial-statements" element={<PermissionRoute permission="tax"><FinancialStatements /></PermissionRoute>} />
                        <Route path="/tax/assets" element={<PermissionRoute permission="tax"><Assets /></PermissionRoute>} />
                        <Route path="/tax/calendar" element={<PermissionRoute permission="tax"><TaxCalendar /></PermissionRoute>} />
                        <Route path="/tax/school-loans" element={<PermissionRoute permission="tax"><SchoolLoans /></PermissionRoute>} />
                        <Route path="/staff/directory" element={<PermissionRoute permission="staff"><StaffDirectory /></PermissionRoute>} />
                        <Route path="/students" element={<Navigate to="/enrollment/students" replace />} />
                        <Route path="/enrollment/classes" element={<PermissionRoute permission="transactions"><Classes /></PermissionRoute>} />
                        <Route path="/enrollment/families" element={<PermissionRoute permission="transactions"><Families /></PermissionRoute>} />
                        <Route path="/enrollment/families/:id" element={<PermissionRoute permission="transactions"><FamilyDetail /></PermissionRoute>} />
                        <Route path="/enrollment/classes/:code" element={<PermissionRoute permission="transactions"><ClassDetail /></PermissionRoute>} />
                        <Route path="/enrollment/payments" element={<PermissionRoute permission="transactions"><Payments /></PermissionRoute>} />
                        <Route path="/enrollment/students" element={<PermissionRoute permission="transactions"><Students /></PermissionRoute>} />
                        <Route path="/enrollment/checklist" element={<PermissionRoute permission="transactions"><PaymentChecklist /></PermissionRoute>} />
                        <Route path="/enrollment/payment-types" element={<Navigate to="/enrollment/payments" replace />} />
                        <Route path="/staff/loans" element={<PermissionRoute permission="staff"><StaffLoans /></PermissionRoute>} />
                        <Route path="/staff/advances" element={<PermissionRoute permission="staff"><AdvancePayments /></PermissionRoute>} />
                        <Route path="/staff/bonuses" element={<PermissionRoute permission="staff"><TeacherBonuses /></PermissionRoute>} />
                        <Route path="/staff/payroll" element={<PermissionRoute permission="staff"><Payroll /></PermissionRoute>} />
                        <Route path="/staff/payroll-reconciliation" element={<Navigate to="/staff/payroll" replace />} />
                        <Route path="/staff/terms" element={<PermissionRoute permission="staff"><Terms /></PermissionRoute>} />
                        <Route path="/inventory/items" element={<PermissionRoute permission="inventory"><InventoryItems /></PermissionRoute>} />
                        <Route path="/inventory/requests" element={<PermissionRoute permission="inventory"><StockRequests /></PermissionRoute>} />
                        <Route path="/inventory/movements" element={<PermissionRoute permission="inventory"><StockMovements /></PermissionRoute>} />
                        <Route path="/inventory/reports" element={<PermissionRoute permission="inventory"><InventoryReport /></PermissionRoute>} />
                        <Route path="/library" element={<PermissionRoute permission="inventory"><Library /></PermissionRoute>} />
                        <Route path="/system-log" element={<PlatformAdminRoute><SystemLog /></PlatformAdminRoute>} />
                        <Route path="/school-requests" element={<PlatformAdminRoute><SchoolRequests /></PlatformAdminRoute>} />
                        <Route path="/school-decisions" element={<PlatformAdminRoute><SchoolDecisions /></PlatformAdminRoute>} />
                        <Route path="/school-profile" element={<PermissionRoute permission="user_management"><SchoolProfile /></PermissionRoute>} />
                        <Route path="/settings" element={<PermissionRoute permission="user_management"><Settings /></PermissionRoute>} />
                        <Route path="/user-management" element={<PermissionRoute permission="user_management"><UserManagement /></PermissionRoute>} />
                        <Route path="/role-management" element={<PermissionRoute permission="user_management"><RoleManagement /></PermissionRoute>} />
                      </Routes>
                    </Suspense>
                  </Layout>
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </NotificationProvider>
  );
}

export default App;
