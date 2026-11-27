#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <omp.h>
int main(int argc,char**argv){
  size_t gb = argc>1?atol(argv[1]):4; int nt = argc>2?atoi(argv[2]):8;
  size_t n = gb*(1UL<<30)/sizeof(uint64_t);
  uint64_t *a = malloc(n*sizeof(uint64_t)); if(!a){perror("malloc");return 1;}
  memset(a,1,n*sizeof(uint64_t));
  double t0=omp_get_wtime(); uint64_t sum=0;
  #pragma omp parallel num_threads(nt) reduction(+:sum)
  {
    size_t per=n/nt, s=omp_get_thread_num()*per;
    uint64_t acc=0;
    for(size_t i=s;i<s+per;i+=8){ acc+=a[i]; acc+=a[i+1]; acc+=a[i+2]; acc+=a[i+3];
                                  acc+=a[i+4]; acc+=a[i+5]; acc+=a[i+6]; acc+=a[i+7]; }
    sum+=acc;
  }
  double dt=omp_get_wtime()-t0;
  printf("%zu GB read in %.3f s = %.2f GB/s (checksum %lu)\n",gb,dt,gb/dt,(unsigned long)sum);
  free(a); return 0;
}
