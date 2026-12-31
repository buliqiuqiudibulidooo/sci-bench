// Composite midpoint quadrature of 4/(1+x*x) on [0,1].
#include <omp.h>
#include <iostream>
#include <iomanip>
#include <string>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    const int n = std::stoi(argv[1]);
    if (n <= 0) return 2;
    int team = 0;
    double sum = 0;
    const double start = omp_get_wtime();
    #pragma omp parallel reduction(+:sum)
    {
        #pragma omp single
        team = omp_get_num_threads();
        #pragma omp for schedule(static)
        for (int i = 0; i < n; ++i) {
            const double x = (i + 0.5) / n;
            sum += 4.0 / (1.0 + x*x);
        }
    }
    double value = sum / n;
    std::cout << std::setprecision(17) << "midpoint-pi-v1 " << n << ' '
              << team << ' ' << omp_get_wtime()-start << ' ' << value << '\n';
}
