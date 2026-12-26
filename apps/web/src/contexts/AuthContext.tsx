import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { login as apiLogin, register as apiRegister, getCurrentUser, getMySchools, createSchool as apiCreateSchool, type SchoolContext } from '../api/client';
import type { User } from '../api/types';
import { activeSchoolId, clearActiveSchool, setActiveSchool } from '../lib/activeSchool';

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, schoolName: string, fullName?: string) => Promise<User>;
  logout: () => void;
  isAuthenticated: boolean;
  schools: SchoolContext[];
  activeSchoolId: number | null;
  selectSchool: (schoolId: number) => void;
  addSchool: (name: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'));
  const [loading, setLoading] = useState(true);
  const [schools, setSchools] = useState<SchoolContext[]>([]);
  const [schoolId, setSchoolId] = useState<number | null>(() => {
    const stored = activeSchoolId();
    return stored ? Number(stored) : null;
  });

  // Load user on mount if token exists
  useEffect(() => {
    const loadUser = async () => {
      if (token) {
        try {
          const availableSchools = await getMySchools();
          const savedId = activeSchoolId();
          const selected = availableSchools.find((school) => String(school.id) === savedId) ?? availableSchools[0];
          setSchools(availableSchools);
          if (selected) {
            setActiveSchool(selected.id);
            setSchoolId(selected.id);
          } else {
            clearActiveSchool();
            setSchoolId(null);
          }
          const userData = await getCurrentUser();
          setUser(userData);
        } catch (error) {
          console.error('Failed to load user:', error);
          // Token might be invalid, clear it
          localStorage.removeItem('token');
          setToken(null);
        }
      }
      setLoading(false);
    };

    loadUser();
  }, [token]);

  const login = async (email: string, password: string) => {
    const response = await apiLogin(email, password);
    const newToken = response.access_token;
    clearActiveSchool();
    localStorage.setItem('token', newToken);
    setToken(newToken);

    const availableSchools = await getMySchools();
    setSchools(availableSchools);
    const selected = availableSchools.find((school) => school.id === response.school_id) ?? availableSchools[0];
    if (selected) {
      setActiveSchool(selected.id);
      setSchoolId(selected.id);
    }
    const userData = await getCurrentUser();
    setUser(userData);
  };

  const register = async (email: string, password: string, schoolName: string, fullName?: string) => {
    // The first user of a new school is activated as its administrator;
    // registrations into an existing school wait for that school's approval.
    return apiRegister(email, password, schoolName, fullName);
  };

  const logout = () => {
    localStorage.removeItem('token');
    clearActiveSchool();
    setToken(null);
    setUser(null);
    setSchools([]);
    setSchoolId(null);
  };

  const selectSchool = (schoolId: number) => {
    if (!schools.some((school) => school.id === schoolId)) return;
    setActiveSchool(schoolId);
    setSchoolId(schoolId);
    window.location.reload();
  };

  const addSchool = async (name: string) => {
    const school = await apiCreateSchool(name);
    const updated = [...schools, school];
    setSchools(updated);
    setActiveSchool(school.id);
    setSchoolId(school.id);
    window.location.reload();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        login,
        register,
        logout,
        isAuthenticated: !!user,
        schools,
        activeSchoolId: schoolId,
        selectSchool,
        addSchool,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
}
